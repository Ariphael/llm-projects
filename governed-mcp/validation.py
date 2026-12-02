import os

from typing import Annotated, Any, Optional
from bson import ObjectId
from pydantic import BaseModel, BeforeValidator, ValidationError, ConfigDict, Field, model_validator

from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

DB_URI = os.getenv("MONGODB_URI")
DB_NAME = os.getenv("DB_NAME")

PyObjectId = Annotated[str, BeforeValidator(str)]

class ClassificationLevel(BaseModel):
  level: str
  roles: Optional[list[str]] = None
  identities: Optional[list[str]] = None

  @model_validator(mode="after")
  def check_roles_or_identities(self) -> "ClassificationLevel":
    if self.level == "public":
      if self.roles or self.identities:
        raise ValueError("'roles' and 'identities' must not be provided")
    elif self.level == "internal":
      if self.identities:
        raise ValueError("'identities' must not be provided")
      elif not self.roles:
        raise ValueError("'roles' must be provided and non-empty")
    elif self.level == "confidential":
      if self.roles:
        raise ValueError("'roles' must not be provided")
      elif not self.identities:
        raise ValueError("'identities' must be provided and non-empty")
    return self

class Metadata(BaseModel):
  classification_level: ClassificationLevel
  owner: str
  retention_category: str
  personal_info_flag: bool
  created_timestamp: str

class DocumentSchema(BaseModel):
  db_id: Optional[PyObjectId] = Field(alias="_id", default=None)
  id: str
  record: str
  metadata: Metadata
  model_config = ConfigDict(
      populate_by_name=True,
      extra="forbid",
  )

client = MongoClient(DB_URI)
db = client.get_database(DB_NAME)
documents = db.get_collection(DB_NAME)

invalid_docs = []

for doc in documents.find():
  try:
    valid_document = DocumentSchema.model_validate(doc)
  except ValidationError as e:
    invalid_docs.append({
      "document_id": str(doc.get("id")),
      "errors": e.errors()
    })

print(f"Found {len(invalid_docs)} invalid documents")
for item in invalid_docs:
  print(item)