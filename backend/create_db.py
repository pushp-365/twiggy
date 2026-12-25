
from app.database import Base, engine
from app.models import (
    User,
    Restaurant,
    Dish,
    Cart,
    CartItem,
    Order,
    OrderItem,
    OrderConfirmation
)

def create_database():
    Base.metadata.create_all(bind=engine)
    print("Twiggy database created successfully!")

if __name__ == "__main__":
    create_database()
