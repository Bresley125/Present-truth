from dotenv import load_dotenv

load_dotenv()

import os 

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-key-change-later'
    SQLALCHEMY_DATABASE_URI = "sqlite:////var/data/present_truth.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False