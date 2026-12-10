import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    # To switch to MySQL later, replace this line with:
    # SQLALCHEMY_DATABASE_URI = "mysql+pymysql://user:password@localhost/campus_booking"
    # (and run: pip install pymysql)
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", "sqlite:///" + os.path.join(BASE_DIR, "campus.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "change-this-secret-in-production-0123456789")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=8)