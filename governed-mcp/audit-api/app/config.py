import os
import re
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

# A bare or schema-qualified identifier, matched in full. The relation name is
# interpolated into SQL (identifiers cannot be bind parameters), so it must be strict.
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?")


@dataclass(frozen=True)
class Settings:
  db_host: str
  db_port: int
  db_name: str
  db_user: str
  db_password: str
  relation: str

  @property
  def dsn(self) -> str:
    return f"postgresql://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_name}"


def _required(name: str) -> str:
  value = os.getenv(name)
  if not value:
    raise RuntimeError(f"Missing required environment variable {name}")
  return value


def load_settings() -> Settings:
  relation = os.getenv("AUDIT_RELATION", "audit_log")
  if not _IDENTIFIER.fullmatch(relation):
    raise RuntimeError(f"Invalid AUDIT_RELATION: {relation!r}")

  return Settings(
    db_host=os.getenv("AUDIT_DB_HOST", "localhost"),
    db_port=int(os.getenv("AUDIT_DB_PORT", "5432")),
    db_name=_required("AUDIT_DB_NAME"),
    db_user=_required("AUDIT_DB_USER"),
    db_password=_required("AUDIT_DB_PASSWORD"),
    relation=relation,
  )
