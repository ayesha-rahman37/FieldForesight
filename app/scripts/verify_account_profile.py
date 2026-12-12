"""Verify the actual login and profile routes with two independent clients."""
import os
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.models.role import Role
from app.models.user import User
from app.routes import account, auth
from app.services.security import hash_password


def main():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)
    password = 'An-isolated-test-only-password'
    with session() as db:
        role = Role(name='farmer'); db.add(role); db.flush()
        db.add_all([User(username='grower', email='grower@example.org', password_hash=hash_password(password), role_id=role.id),
                    User(username='other-grower', email='other@example.org', password_hash=hash_password(password), role_id=role.id)])
        db.commit()

    def isolated_db():
        with session() as db:
            yield db

    site = FastAPI()
    site.dependency_overrides[get_db] = isolated_db
    site.include_router(auth.router, prefix='/api/auth')
    site.include_router(account.router)
    one, two, other, guest = [TestClient(site, base_url='https://testserver') for _ in range(4)]

    def login(client, identity):
        res = client.post('/api/auth/login', json={'username': identity, 'password': password})
        assert res.status_code == 200, res.status_code
        assert res.json() == {'token_type': 'cookie'}
        return client.cookies.get('session_token')

    a, b, c = login(one, 'grower'), login(two, ' GROWER@EXAMPLE.ORG '), login(other, 'other-grower')
    assert a != b
    assert one.get('/api/auth/me').json()['id'] == two.get('/api/auth/me').json()['id']
    assert one.post('/api/auth/login', json={'username':'grower','password':'wrong'}).status_code == 401
    saved = one.put('/api/auth/profile', json={'display_name':'Test Grower', 'district':'Dhaka'})
    assert saved.status_code == 200
    assert two.get('/api/auth/profile').json()['display_name'] == 'Test Grower'
    assert other.get('/api/auth/profile').json()['display_name'] is None
    assert one.put('/api/auth/profile', json={'role':'admin'}).status_code == 422
    assert guest.get('/api/auth/profile').status_code == 401
    assert one.post('/api/auth/reset/request', json={'email':'grower@example.org'}).status_code == 404
    print('PASS: same account across two sessions, profile persistence and isolation; no reset route')


if __name__ == '__main__':
    main()
