from app.storage.postgres import Base, engine


def init_db():
    Base.metadata.create_all(bind=engine)
    print("DATABASE INITIALIZED")


if __name__ == "__main__":
    init_db()