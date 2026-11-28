from alembic import context

from app.core.config import get_settings
from app.core.database import make_database
from app.models import Base

settings = get_settings()
target_metadata = Base.metadata

if context.is_offline_mode():
    context.configure(url=settings.database_url.get_secret_value(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine, _ = make_database(settings)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
