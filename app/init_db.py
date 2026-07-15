from app.storage.postgres import init_db as apply_migrations


def init_db():
    apply_migrations()


if __name__ == "__main__":
    init_db()
