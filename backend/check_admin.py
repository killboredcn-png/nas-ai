from app import create_app
from app.models.user import User
from config import Config

app = create_app()
with app.app_context():
    user = User.query.filter_by(username=Config.ADMIN_USERNAME).first()
    if user:
        print(f"Username: {user.username}")
        print(f"Password from config: {Config.ADMIN_PASSWORD}")
        print(f"Password is set: {hasattr(user, 'password_hash')}")
    else:
        print("No admin user found")
