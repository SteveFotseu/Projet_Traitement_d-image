from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from geoalchemy2 import Geometry
from sqlalchemy import Column, Integer, String, Float, ForeignKey, text
from sqlalchemy.orm import relationship

import json
from shapely.geometry import shape
from geoalchemy2.shape import from_shape

# Import models and static data from app.py
from app import Region, Department, Commune, ProductionData

# --- Data Definitions ---
FILIERES_PRODUITS = {
    "Agriculture": [
        "Banane plantain", "Manioc", "Maïs", "Macabo/taro", "Igname",
        "Mil/sorgho", "Pomme de terre", "Riz", "Arachide", "Cacao"
    ],
    "Élevage": ["Bovins", "Ovins", "Volailles", "Lait"],
    "Pêche": ["Poisson de mer", "Poisson d'eau douce"]
}

PRODUCTION_DATA = {
    'Extrême-Nord': {
        'Mil/sorgho': 450000, 'Riz': 80000, 'Maïs': 275000, 'Bovins': 40000, "Poisson d'eau douce": 5000
    },
    'Nord': {
        'Maïs': 180000, 'Mil/sorgho': 75000, 'Arachide': 50000, 'Bovins': 50000, "Poisson d'eau douce": 20000
    },
    'Adamaoua': {
        'Maïs': 120000, 'Manioc': 200000, 'Bovins': 60000, 'Lait': 70000
    },
    'Ouest': {
        'Pomme de terre': 160000, 'Macabo/taro': 400000, 'Maïs': 250000, 'Volailles': 50000, 'Igname': 50000
    },
    'Nord-Ouest': {
        'Pomme de terre': 160000, 'Macabo/taro': 350000, 'Maïs': 150000, 'Volailles': 20000
    },
    'Centre': {
        'Manioc': 1500000, 'Banane plantain': 900000, 'Macabo/taro': 300000, 'Cacao': 60000, 'Volailles': 15000
    },
    'Sud': {
        'Cacao': 120000, 'Banane plantain': 1000000, 'Manioc': 800000, "Poisson de mer": 10000
    },
    'Littoral': {
        'Banane plantain': 600000, 'Macabo/taro': 200000, "Poisson de mer": 40000, 'Cacao': 30000
    },
    'Est': {
        'Cacao': 80000, 'Manioc': 700000, 'Banane plantain': 500000, "Poisson d'eau douce": 8000
    },
    'Sud-Ouest':{
        'Cacao': 95000, 'Banane plantain': 700000, 'Macabo/taro': 150000, "Poisson de mer": 25000
    }
}


# Database connection parameters (duplicate from app.py for standalone execution)
DB_HOST = "localhost"
DB_NAME = "geoproduction_db"
DB_USER = "postgres"
DB_PASSWORD = "postgres"

# Initialize Flask app and SQLAlchemy for this script
app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

def load_geojson(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)

def init_db_and_extensions():
    with app.app_context():
        try:
            print("Ensuring PostGIS extension is enabled...")
            db.session.execute(text('CREATE EXTENSION IF NOT EXISTS postgis'))
            db.session.commit()
            print("PostGIS extension ensured.")

            print("Dropping and recreating tables with raw SQL...")

            # Drop tables in reverse order of creation due to foreign keys
            db.session.execute(text('DROP TABLE IF EXISTS production_data CASCADE'))
            db.session.execute(text('DROP TABLE IF EXISTS communes CASCADE'))
            db.session.execute(text('DROP TABLE IF EXISTS departments CASCADE'))
            db.session.execute(text('DROP TABLE IF EXISTS regions CASCADE'))
            
            # Create tables with raw SQL
            db.session.execute(text('''
                CREATE TABLE regions (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR UNIQUE NOT NULL,
                    geom GEOMETRY(MULTIPOLYGON, 4326)
                )
            '''))
            db.session.execute(text('''
                CREATE TABLE departments (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR UNIQUE NOT NULL,
                    geom GEOMETRY(MULTIPOLYGON, 4326),
                    region_id INTEGER NOT NULL,
                    FOREIGN KEY(region_id) REFERENCES regions(id)
                )
            '''))
            db.session.execute(text('''
                CREATE TABLE communes (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR UNIQUE NOT NULL,
                    geom GEOMETRY(MULTIPOLYGON, 4326),
                    department_id INTEGER NOT NULL,
                    FOREIGN KEY(department_id) REFERENCES departments(id)
                )
            '''))
            db.session.execute(text('''
                CREATE TABLE production_data (
                    id SERIAL PRIMARY KEY,
                    filiere VARCHAR NOT NULL,
                    product VARCHAR NOT NULL,
                    tonnes FLOAT NOT NULL,
                    region_id INTEGER,
                    department_id INTEGER,
                    commune_id INTEGER,
                    FOREIGN KEY(region_id) REFERENCES regions(id),
                    FOREIGN KEY(department_id) REFERENCES departments(id),
                    FOREIGN KEY(commune_id) REFERENCES communes(id)
                )
            '''))

            db.session.commit()
            print("Tables created successfully via raw SQL.")
        except Exception as e:
            db.session.rollback()
            print(f"Error during database initialization: {e}")
            raise

def populate_database():
    with app.app_context():
        # Step 1: Populate Regions, Departments, and Communes first
        print("Populating Regions...")
        regions_geojson = load_geojson('data/cmr_admin1.geojson')
        regions_map = {f['properties']['adm1_name1']: f for f in regions_geojson['features']}
        
        region_objects = {}
        for name, feature in regions_map.items():
            geom = from_shape(shape(feature['geometry']), srid=4326)
            region = Region(name=name, geom=geom)
            db.session.add(region)
            region_objects[name] = region
        db.session.commit()
        print(f"Loaded {len(region_objects)} regions.")

        print("Populating Departments...")
        departments_geojson = load_geojson('data/cmr_admin2.geojson')
        department_objects = {}
        for feature in departments_geojson['features']:
            props = feature['properties']
            dept_name = props['adm2_name1']
            region_name = props['adm1_name1']
            region = region_objects.get(region_name)
            if not region:
                continue
            geom = from_shape(shape(feature['geometry']), srid=4326)
            department = Department(name=dept_name, geom=geom, region=region)
            db.session.add(department)
            department_objects[dept_name] = department
        db.session.commit()
        print(f"Loaded {len(department_objects)} departments.")

        print("Populating Communes...")
        communes_geojson = load_geojson('data/cmr_admin3.geojson')
        for feature in communes_geojson['features']:
            props = feature['properties']
            commune_name = props['adm3_name1']
            dept_name = props['adm2_name1']
            department = department_objects.get(dept_name)
            if not department:
                continue
            geom = from_shape(shape(feature['geometry']), srid=4326)
            commune = Commune(name=commune_name, geom=geom, department=department)
            db.session.add(commune)
        db.session.commit()
        print("Communes loaded.")

        # Step 2: Clear and Populate Production Data
        print("Populating Production Data for all levels...")
        db.session.query(ProductionData).delete()
        db.session.commit()

        for region_name, productions in PRODUCTION_DATA.items():
            region = region_objects.get(region_name)
            if not region:
                continue

            for product, tonnes in productions.items():
                filiere = next((f for f, p_list in FILIERES_PRODUITS.items() if product in p_list), "N/A")
                
                # Link to Region
                db.session.add(ProductionData(filiere=filiere, product=product, tonnes=tonnes, region=region))

                # Link to Departments in that Region
                for dept in region.departments:
                    db.session.add(ProductionData(filiere=filiere, product=product, tonnes=tonnes, department=dept))
                    
                    # Link to Communes in that Department
                    for comm in dept.communes:
                        db.session.add(ProductionData(filiere=filiere, product=product, tonnes=tonnes, commune=comm))
        
        db.session.commit()
        print("Production data populated for all levels.")
        print("Database population complete!")

if __name__ == '__main__':
    init_db_and_extensions()
    populate_database()