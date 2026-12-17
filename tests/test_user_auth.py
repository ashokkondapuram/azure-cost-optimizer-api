"""Tests for local app user bootstrap and authentication."""

import uuid
from unittest.mock import patch

from pydantic import SecretStr

from app.database import SessionLocal, init_db
from app.models import AppUser
from app.user_auth import (
    ROLE_ADMIN,
    ROLE_VIEWER,
    authenticate_user,
    create_app_user,
    ensure_default_admin,
    ensure_default_viewer,
    hash_password,
    reset_app_user_password,
    verify_password,
)


def test_hash_password_accepts_secret_str():
    secret = SecretStr("password123")
    stored = hash_password(secret)
    assert verify_password(secret, stored)
    assert verify_password("password123", stored)


def test_ensure_default_admin_accepts_secret_str_password():
    init_db()
    db = SessionLocal()
    try:
        db.query(AppUser).delete()
        db.commit()

        mock_settings = type(
            "Settings",
            (),
            {
                "admin_username": "admin",
                "admin_password": SecretStr("adminpass99"),
                "is_production": False,
            },
        )()
        with patch("app.user_auth.get_settings", return_value=mock_settings):
            ensure_default_admin(db)

        admin = db.query(AppUser).filter(AppUser.username == "admin").first()
        assert admin is not None
        assert admin.role == ROLE_ADMIN
        assert authenticate_user(db, "admin", "adminpass99") is not None
    finally:
        db.close()


def test_viewer_user_bootstrapped_with_no_admin_privileges():
    init_db()
    db = SessionLocal()
    try:
        db.query(AppUser).delete()
        db.commit()

        ensure_default_admin(db)
        ensure_default_viewer(db)

        admin = db.query(AppUser).filter(AppUser.username == "admin").first()
        viewer = db.query(AppUser).filter(AppUser.username == "viewer").first()

        assert admin is not None
        assert admin.role == ROLE_ADMIN
        assert viewer is not None
        assert viewer.role == ROLE_VIEWER

        assert authenticate_user(db, "viewer", "viewer") is not None
        assert authenticate_user(db, "viewer", "wrong") is None
    finally:
        db.close()


def test_ensure_default_viewer_is_idempotent():
    init_db()
    db = SessionLocal()
    try:
        ensure_default_viewer(db)
        count_before = db.query(AppUser).filter(AppUser.username == "viewer").count()
        ensure_default_viewer(db)
        count_after = db.query(AppUser).filter(AppUser.username == "viewer").count()
        assert count_before == count_after == 1
    finally:
        db.close()


def test_create_and_reset_user_password():
    init_db()
    db = SessionLocal()
    try:
        suffix = uuid.uuid4().hex[:8]
        user = create_app_user(
            db,
            username=f"testuser_{suffix}",
            password="password123",
            display_name="Test User",
            role=ROLE_VIEWER,
        )
        assert user.role == ROLE_VIEWER
        assert authenticate_user(db, user.username, "password123") is not None

        reset_app_user_password(db, user.id, "newpassword99")
        assert authenticate_user(db, user.username, "password123") is None
        assert authenticate_user(db, user.username, "newpassword99") is not None
        assert verify_password("newpassword99", user.password_hash)
    finally:
        db.query(AppUser).filter(AppUser.username.like("testuser_%")).delete()
        db.commit()
        db.close()


def _patched_db(tmp_path, name):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import app.database as database
    from app.models import Base

    eng = create_engine(f"sqlite:///{tmp_path}/{name}.db")
    Base.metadata.create_all(bind=eng)  # all tables incl. app_users, no rows
    Session = sessionmaker(bind=eng)
    return database, eng, Session


def test_migrate_schema_seeds_users_when_table_exists_but_empty(tmp_path):
    database, eng, Session = _patched_db(tmp_path, "empty_users")
    with patch.object(database, "engine", eng), patch.object(database, "SessionLocal", Session):
        database.migrate_schema()
    with Session() as s:
        assert s.query(AppUser).filter(AppUser.username == "admin").first() is not None


def test_migrate_schema_does_not_add_users_when_some_exist(tmp_path):
    database, eng, Session = _patched_db(tmp_path, "has_users")
    with Session() as s:
        s.add(AppUser(id=str(uuid.uuid4()), username="someone", password_hash=hash_password("pw-12345678"), role=ROLE_ADMIN))
        s.commit()
    with patch.object(database, "engine", eng), patch.object(database, "SessionLocal", Session):
        database.migrate_schema()
    with Session() as s:
        assert [u.username for u in s.query(AppUser).all()] == ["someone"]


def test_migrate_schema_on_fresh_database_bootstraps_default_users(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import app.database as database

    fresh = create_engine(f"sqlite:///{tmp_path}/fresh.db")
    with patch.object(database, "engine", fresh), patch.object(
        database, "SessionLocal", sessionmaker(bind=fresh)
    ):
        database.migrate_schema()
        db = database.SessionLocal()
        try:
            assert db.query(AppUser).filter(AppUser.username == "admin").first() is not None
        finally:
            db.close()
