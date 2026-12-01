import json
import unittest
from contextlib import contextmanager
from pathlib import Path
from secrets import token_urlsafe
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.db import middleware, session as db
from app.main import app
from app.schemas.users import UserCreate, UserRole
from app.services.users import signup

BACKEND = Path(__file__).resolve().parents[1]
CATALOGS = "/api/v1/object-types"
RECORDS = "/api/v1/records"
USERS = "/api/v1/users"


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = []
        cls.addClassCleanup(cls.save_results)
        cls.addClassCleanup(db.engine.dispose)

    @classmethod
    def save_results(cls):
        path = BACKEND / "test_results.json"
        path.write_text(json.dumps(cls.results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"HTTP checks: {len(cls.results)}. Results: {path}")

    def setUp(self):
        self.schema = "test_flexventory_" + uuid4().hex
        self.original_engine = db.engine
        with self.original_engine.begin() as connection:
            connection.execute(CreateSchema(self.schema))
        self.engine = create_engine(self.original_engine.url, connect_args={
            "options": f"-csearch_path={self.schema}", "connect_timeout": 5,
        })
        self.addCleanup(self.drop_schema)
        self.enterContext(patch.object(db, "engine", self.engine))
        self.enterContext(patch.object(middleware, "engine", self.engine))
        config = Config(str(BACKEND / "alembic.ini"))
        config.set_main_option("path_separator", "os")
        command.upgrade(config, "head")
        self.password = token_urlsafe(18)
        with Session(self.engine) as session, session.begin():
            token = db.current_session.set(session)
            try:
                admin = signup(UserCreate(username="test_admin", password=self.password, role=UserRole.admin))
                self.admin_id = str(admin.id)
            finally:
                db.current_session.reset(token)
        self.client = self.enterContext(TestClient(app))
        with self.check("POST", USERS + "/signin", 200, json={
            "username": "test_admin", "password": self.password,
        }) as response:
            self.assertEqual(response.json()["role"], "admin")

    def drop_schema(self):
        self.engine.dispose()
        with self.original_engine.begin() as connection:
            connection.execute(DropSchema(self.schema, cascade=True))

    @contextmanager
    def check(self, method, endpoint, status=200, **kwargs):
        result = {
            "test_name": self._testMethodName, "method": method, "endpoint": endpoint,
            "expected_status": status, "http_status": None, "result": "failed",
        }
        self.results.append(result)
        response = self.client.request(method, endpoint, **kwargs)
        result["http_status"] = response.status_code
        self.assertEqual(response.status_code, status, response.text)
        yield response
        result["result"] = "passed"

    def create(self, endpoint, data):
        with self.check("POST", endpoint, 201, json=data) as response:
            return response.json()["id"]

    def catalog(self, name, properties=None, required=None, **kwargs):
        return self.create(CATALOGS, {
            "name": name, "instance_schema": {
                "type": "object", "properties": properties or {},
                "required": required or [], "additionalProperties": False,
            }, **kwargs,
        })

    def record(self, catalog, name, data):
        return self.create(RECORDS, {"object_type_id": catalog, "name": name, "data": data})

    def test_users_and_permissions(self):
        admin_cookies = dict(self.client.cookies)
        with self.check("GET", USERS + "/me") as response:
            self.assertEqual(response.json()["id"], self.admin_id)
            self.assertNotIn("password_hash", response.json())
        with self.check("POST", USERS + "/signin", 401, json={"username": "test_admin", "password": "x"}):
            pass
        with self.check("POST", USERS + "/signup", 409, json={
            "username": "TEST_ADMIN", "password": self.password,
        }):
            pass
        credentials = {"username": "test_viewer", "password": token_urlsafe(18)}
        viewer = self.create(USERS + "/signup", {**credentials, "role": "viewer"})
        self.client.cookies.clear()
        with self.check("GET", RECORDS, 401):
            pass
        with self.check("POST", USERS + "/signin", json=credentials):
            pass
        viewer_cookies = dict(self.client.cookies)
        with self.check("GET", RECORDS) as response:
            self.assertEqual(response.json(), [])
        with self.check("POST", CATALOGS, 403, json={}):
            pass
        with self.check("GET", USERS, 403):
            pass
        self.client.cookies.clear()
        self.client.cookies.update(admin_cookies)
        with self.check("PATCH", f"{USERS}/{viewer}/role", json={"role": "editor"}) as response:
            self.assertEqual(response.json()["role"], "editor")
        self.client.cookies.clear()
        self.client.cookies.update(viewer_cookies)
        self.catalog("Editor can create")
        with self.check("GET", USERS, 403):
            pass
        self.client.cookies.clear()
        self.client.cookies.update(admin_cookies)
        with self.check("PATCH", f"{USERS}/{self.admin_id}/status", 409, json={"is_active": False}):
            pass
        with self.check("PATCH", f"{USERS}/{viewer}/status", json={"is_active": False}):
            pass
        self.client.cookies.clear()
        self.client.cookies.update(viewer_cookies)
        with self.check("GET", RECORDS, 401):
            pass
        with self.check("POST", USERS + "/signin", 401, json=credentials):
            pass
        self.client.cookies.update(admin_cookies)
        with self.check("POST", USERS + "/logout", 204):
            pass
        with self.check("GET", USERS + "/me", 401):
            pass

    def test_catalogs_and_inheritance(self):
        properties = {"count": {"type": "integer", "minimum": 1}}
        parent = self.catalog("Parent", properties, ["count"])
        child = self.catalog("Child", parent_id=parent, inherit_parent_schema=True)
        with self.check("GET", f"{CATALOGS}/{child}") as response:
            self.assertEqual(response.json()["effective_schema"]["properties"], properties)
        item = self.record(child, "Item", {"count": 2})
        with self.check("POST", RECORDS, 422, json={"object_type_id": child, "name": "Invalid", "data": {}}):
            pass
        with self.check("PATCH", f"{CATALOGS}/{child}", 409, json={"name": "PARENT"}):
            pass
        with self.check("PATCH", f"{CATALOGS}/{parent}", 409, json={"parent_id": child}):
            pass
        incompatible = {"type": "object", "properties": {"count": {"type": "string"}}}
        with self.check("PATCH", f"{CATALOGS}/{parent}", 409, json={"instance_schema": incompatible}):
            pass
        with self.check("GET", f"{CATALOGS}/{child}") as response:
            self.assertEqual(response.json()["effective_schema"]["properties"], properties)
        with self.check("PATCH", f"{CATALOGS}/{child}", json={"name": "Renamed"}) as response:
            self.assertEqual(response.json()["name"], "Renamed")
        with self.check("DELETE", f"{CATALOGS}/{parent}", 409):
            pass
        with self.check("DELETE", f"{CATALOGS}/{child}", 409):
            pass
        with self.check("DELETE", f"{RECORDS}/{item}", 204):
            pass
        with self.check("DELETE", f"{CATALOGS}/{child}", 204):
            pass
        with self.check("DELETE", f"{CATALOGS}/{parent}", 204):
            pass
        with self.check("GET", CATALOGS) as response:
            self.assertEqual(response.json(), [])

    def test_record_lifecycle_and_validation(self):
        catalog = self.catalog("Assets", {"number": {"type": "integer", "minimum": 1}}, ["number"])
        item = self.record(catalog, "Asset", {"number": 1})
        with self.check("GET", f"{RECORDS}/{item}") as response:
            self.assertEqual(response.json()["data"], {"number": 1})
        with self.check("GET", RECORDS, params={"object_type_id": catalog}) as response:
            self.assertEqual([row["id"] for row in response.json()], [item])
        with self.check("PATCH", f"{RECORDS}/{item}", 422, json={"data": {"number": 0}}):
            pass
        with self.check("GET", f"{RECORDS}/{item}") as response:
            self.assertEqual(response.json()["data"], {"number": 1})
        with self.check("PATCH", f"{RECORDS}/{item}", json={"name": "Updated", "data": {"number": 2}}):
            pass
        with self.check("GET", f"{RECORDS}/{item}") as response:
            self.assertEqual(response.json()["name"], "Updated")
            self.assertEqual(response.json()["data"], {"number": 2})
        with self.check("GET", RECORDS + "/invalid", 422):
            pass
        with self.check("GET", f"{RECORDS}/{uuid4()}", 404):
            pass
        with self.check("DELETE", f"{RECORDS}/{item}", 204):
            pass
        with self.check("GET", f"{RECORDS}/{item}", 404):
            pass

    def test_reference_arrays_and_exclusivity(self):
        modules = self.catalog("Modules")
        module = self.record(modules, "Module", {})
        other = self.catalog("Other")
        wrong = self.record(other, "Wrong target", {})
        devices = self.catalog("Devices", {"modules": {
            "type": "array", "minItems": 2, "maxItems": 2, "items": {
                "type": ["string", "null"], "x-reference": {
                    "object_type_id": modules, "exclusive": True,
                    "reverse_title": "Installed in", "reverse_empty": "Not installed",
                },
            },
        }}, ["modules"])
        first = self.record(devices, "First", {"modules": [module, None]})
        for values, status in (([module, None], 409), ([module, module], 409),
                               ([wrong, None], 422), ([module], 422)):
            with self.check("POST", RECORDS, status, json={
                "name": "Rejected", "object_type_id": devices, "data": {"modules": values},
            }):
                pass
        with self.check("DELETE", f"{RECORDS}/{module}", 409):
            pass
        with self.check("PATCH", f"{RECORDS}/{module}", 409, json={"object_type_id": other}):
            pass
        with self.check("GET", f"/records/{module}") as response:
            self.assertIn(f'href="/records/{first}"', response.text)
        with self.check("PATCH", f"{RECORDS}/{first}", json={"data": {"modules": [None, None]}}):
            pass
        second = self.record(devices, "Second", {"modules": [module, None]})
        with self.check("GET", f"/records/{module}") as response:
            self.assertIn(f'href="/records/{second}"', response.text)
            self.assertNotIn(f'href="/records/{first}"', response.text)

    def test_web_pages_and_model_values(self):
        makers = self.catalog("Manufacturers")
        maker = self.record(makers, "Maker", {})
        reference = {"type": "string", "x-reference": {"object_type_id": makers}}
        models = self.catalog("Models", {
            "manufacturer": reference, "capacity": {"type": "integer"},
        })
        model = self.record(models, "Prototype", {"manufacturer": maker, "capacity": 16})
        assets = self.catalog("Assets", {
            "model": {"type": "string", "x-reference": {"object_type_id": models}},
            "capacity": {"type": "integer"},
        })
        asset = self.record(assets, "Asset", {"model": model})
        for page in ("/", "/account", "/users", "/types/new", f"/types/{assets}/edit",
                     f"/records/new?object_type_id={assets}", f"/records/{asset}/edit", "/docs"):
            with self.check("GET", page) as response:
                self.assertIn("<html", response.text.lower())
        with self.check("GET", "/static/css/styles.css") as response:
            self.assertIn("display: flex;", response.text)
        with self.check("GET", f"/records/{asset}") as response:
            self.assertIn(f'href="/records/{maker}"', response.text)
            self.assertRegex(response.text, r"<dd>\s*16\s*</dd>")
        with self.check("GET", f"/?object_type_id={assets}") as response:
            self.assertIn(f'href="/records/{maker}"', response.text)
            self.assertRegex(response.text, r"<td[^>]*>\s*16\s*</td>")
        with self.check("PATCH", f"{RECORDS}/{asset}", json={"data": {"model": model, "capacity": 0}}):
            pass
        with self.check("GET", f"/records/{asset}") as response:
            self.assertRegex(response.text, r"<dd>\s*0\s*</dd>")
        with self.check("GET", "/") as response:
            self.assertNotIn('class="column-picker"', response.text)
        self.client.cookies.clear()
        with self.check("GET", "/", 303, follow_redirects=False) as response:
            self.assertEqual(response.headers["location"], "/login")
        with self.check("GET", "/login") as response:
            self.assertIn("Войти", response.text)


if __name__ == "__main__":
    unittest.main()

