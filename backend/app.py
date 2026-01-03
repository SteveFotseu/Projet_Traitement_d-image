from flask import Flask, jsonify, request
from flask_cors import CORS
import json
import random
import itertools
from flask_sqlalchemy import SQLAlchemy


app = Flask(__name__)
CORS(app)

# Database connection parameters
DB_HOST = "localhost"
DB_NAME = "geoproduction_db"
DB_USER = "postgres"
DB_PASSWORD = "postgres"

# Configure SQLAlchemy
app.config["SQLALCHEMY_DATABASE_URI"] = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}/{DB_NAME}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False # Disable tracking modifications for performance
db = SQLAlchemy(app)

# Import necessary for GeoAlchemy2
from geoalchemy2 import Geometry
from sqlalchemy import Column, Integer, String, Float, ForeignKey, func
from sqlalchemy.orm import relationship

# --- Database Models ---
class Region(db.Model):
    __tablename__ = 'regions'
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    geom = Column(Geometry('MULTIPOLYGON', srid=4326, spatial_index=True)) # For spatial data

    departments = relationship('Department', back_populates='region')
    production_data = relationship('ProductionData', back_populates='region')

    def __repr__(self):
        return f'<Region {self.name}>'

class Department(db.Model):
    __tablename__ = 'departments'
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    geom = Column(Geometry('MULTIPOLYGON', srid=4326, spatial_index=True)) # For spatial data
    region_id = Column(Integer, ForeignKey('regions.id'), nullable=False)

    region = relationship('Region', back_populates='departments')
    communes = relationship('Commune', back_populates='department')
    production_data = relationship('ProductionData', back_populates='department')

    def __repr__(self):
        return f'<Department {self.name}>'

class Commune(db.Model):
    __tablename__ = 'communes'
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    geom = Column(Geometry('MULTIPOLYGON', srid=4326, spatial_index=True)) # For spatial data
    department_id = Column(Integer, ForeignKey('departments.id'), nullable=False)

    department = relationship('Department', back_populates='communes')
    production_data = relationship('ProductionData', back_populates='commune')

    def __repr__(self):
        return f'<Commune {self.name}>'

class ProductionData(db.Model):
    __tablename__ = 'production_data'
    id = Column(Integer, primary_key=True)
    filiere = Column(String, nullable=False)
    product = Column(String, nullable=False)
    tonnes = Column(Float, nullable=False)

    region_id = Column(Integer, ForeignKey('regions.id'), nullable=True)
    department_id = Column(Integer, ForeignKey('departments.id'), nullable=True)
    commune_id = Column(Integer, ForeignKey('communes.id'), nullable=True)

    region = relationship('Region', back_populates='production_data')
    department = relationship('Department', back_populates='production_data')
    commune = relationship('Commune', back_populates='production_data')

    def __repr__(self):
        return f'<ProductionData {self.filiere} - {self.product} in Region {self.region_id}>'

def build_geojson_response(results):
    features = []
    for row in results:
        # The row is a tuple where the last element is the GeoJSON string
        properties = row[:-1]
        geom_json = json.loads(row[-1]) # The GeoJSON geometry
        
        # Create a dictionary of properties from the query result
        # Assuming column names are consistent
        prop_dict = {
            'name': properties[0],
            'filiere': properties[1],
            'product': properties[2],
            'tonnes': properties[3]
        }

        features.append({
            "type": "Feature",
            "geometry": geom_json,
            "properties": prop_dict
        })
    
    return {
        "type": "FeatureCollection",
        "features": features
    }

@app.route('/')
def home():
    return '<h1>Geo-production API</h1><p>Use /api/regions, /api/departments, or /api/communes.</p>'

@app.route('/api/regions')
def get_regions():
    filiere = request.args.get('filiere', default=None, type=str)
    
    query = db.session.query(
        Region.name,
        ProductionData.filiere,
        ProductionData.product,
        ProductionData.tonnes,
        func.ST_AsGeoJSON(Region.geom).label('geojson')
    ).join(ProductionData, Region.id == ProductionData.region_id)

    if filiere and filiere.lower() != 'all':
        query = query.filter(ProductionData.filiere == filiere)

    results = query.all()
    return jsonify(build_geojson_response(results))

@app.route('/api/departments')
def get_departments():
    filiere = request.args.get('filiere', default=None, type=str)
    
    query = db.session.query(
        Department.name,
        ProductionData.filiere,
        ProductionData.product,
        ProductionData.tonnes,
        func.ST_AsGeoJSON(Department.geom).label('geojson')
    ).join(ProductionData, Department.id == ProductionData.department_id)

    if filiere and filiere.lower() != 'all':
        query = query.filter(ProductionData.filiere == filiere)

    results = query.all()
    return jsonify(build_geojson_response(results))

@app.route('/api/communes')
def get_communes():
    filiere = request.args.get('filiere', default=None, type=str)
    
    query = db.session.query(
        Commune.name,
        ProductionData.filiere,
        ProductionData.product,
        ProductionData.tonnes,
        func.ST_AsGeoJSON(Commune.geom).label('geojson')
    ).join(ProductionData, Commune.id == ProductionData.commune_id)

    if filiere and filiere.lower() != 'all':
        query = query.filter(ProductionData.filiere == filiere)

    results = query.all()
    return jsonify(build_geojson_response(results))

if __name__ == '__main__':
    app.run(debug=True)