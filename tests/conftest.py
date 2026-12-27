import pytest
from app import create_app
from config import TestingConfig
from extensions import db
from models.admin import Admin
from seed import seed_defaults


@pytest.fixture
def app():
    application = create_app(TestingConfig)
    with application.app_context():
        db.create_all()
        seed_defaults(include_sample_data=True)
        yield application
        db.session.remove()
        db.session.execute(db.text("PRAGMA foreign_keys=OFF"))
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def admin(app):
    return Admin.query.filter_by(username="owner").first()
