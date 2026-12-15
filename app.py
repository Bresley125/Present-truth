from flask import Flask
from config import Config
from extensions import db, login_manager
from routes.main import main
from routes.auth import auth
from routes.payments import payments
from services.downloads import downloads


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)

    from models.user import User
    from models.purchase import Purchase

    with app.app_context():
        db.create_all()

    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(payments)
    app.register_blueprint(downloads)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)

    
