from pydantic import BaseModel, Field, ConfigDict


class BillFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, description="Ονοματεπώνυμο δικαιούχου/πελάτη του λογαριασμού")
    street_address: str | None = Field(default=None, description="Οδός και αριθμός της διεύθυνσης παροχής, όχι διεύθυνση αλληλογραφίας αν διαφέρει")
    postal_code: str | None = Field(default=None, description="Ταχυδρομικός κώδικας διεύθυνσης παροχής")
    city_or_area: str | None = Field(default=None, description="Πόλη ή περιοχή της διεύθυνσης παροχής")
    supply_number: str | None = Field(default=None, description="Αριθμός παροχής ηλεκτρικής ενέργειας, όχι κωδικός πληρωμής, αριθμός λογαριασμού ή αριθμός μετρητή")
    provider: str | None = Field(default=None, description="Πάροχος ηλεκτρικής ενέργειας, αν αναγνωρίζεται")
    field_notes: list[str] = Field(default_factory=list, description="Σύντομες σημειώσεις για ασάφειες ή πεδία που χρειάζονται έλεγχο")
