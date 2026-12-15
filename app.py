from flask import Flask
from config import Config
from extensions import db, login_manager
from routes.main import main
from routes.auth import auth
from routes.payments import payments
from routes.password_reset import password_reset
from services.downloads import downloads


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)

    from models.user import User
    from models.purchase import Purchase
    from models.password_reset import PasswordReset

    with app.app_context():
        db.create_all()

    app.register_blueprint(main)
    app.register_blueprint(auth)
    app.register_blueprint(payments)
    app.register_blueprint(downloads)
    app.register_blueprint(password_reset)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)

    
