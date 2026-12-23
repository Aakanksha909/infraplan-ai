from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
Role = Literal['developer', 'data', 'business', 'manager']
City = Literal['Hyderabad', 'Visakhapatnam', 'Pune', 'Chennai', 'Bengaluru']
ROLES = ('developer', 'data', 'business', 'manager')
# Fictional internal workload policy, not universal hardware standards.
SPECS = {'developer': (16, 512, 0), 'data': (32, 1024, 8), 'business': (8, 256, 0), 'manager': (16, 512, 0)}

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')

class Offer(Strict):
    id: str = Field(pattern='^[A-Za-z0-9_-]{1,40}$')
    supplier: str = Field(min_length=1, max_length=80)
    role: Role
    name: str = Field(min_length=1, max_length=120)
    ram: int = Field(ge=1, le=256)
    ssd: int = Field(ge=64, le=8192)
    gpu: int = Field(ge=0, le=48)
    price: int = Field(gt=0, le=1000000)
    gst: int = Field(ge=0, le=40)
    stock: int = Field(ge=0, le=500)
    days: int = Field(ge=1, le=365)
    warranty: int = Field(ge=0, le=60)
    annual_cost: int = Field(ge=0, le=200000)
    performance: int = Field(ge=1, le=100)
    city: City
    valid_until: date
    reference: str = Field(min_length=1, max_length=120)

class Requirements(Strict):
    city: City = 'Hyderabad'
    developer: int = Field(default=25, ge=0, le=100)
    data: int = Field(default=10, ge=0, le=100)
    business: int = Field(default=10, ge=0, le=100)
    manager: int = Field(default=5, ge=0, le=100)
    budget: int = Field(default=4500000, ge=0, le=100000000)
    deadline: int = Field(default=21, ge=1, le=365)
    min_warranty: int = Field(default=24, ge=0, le=60)
    vendor_cap: int = Field(default=70, ge=1, le=100)
    allow_reuse: bool = True
    as_of: date = date(2026, 12, 23)

    @property
    def headcount(self):
        return sum((getattr(self, role) for role in ROLES))

    @model_validator(mode='after')
    def check_count(self):
        if not 1 <= self.headcount <= 150:
            raise ValueError('Total employees must be 1–150')
        return self

class Scenario(Strict):
    unavailable: str = Field(default='', max_length=80)
    price_increase: int = Field(default=0, ge=0, le=100)
    delay: int = Field(default=0, ge=0, le=365)

class PlanRequest(Strict):
    requirements: Requirements = Field(default_factory=Requirements)
    quotes: list[Offer] = Field(default_factory=list, max_length=100)
    scenario: Scenario = Field(default_factory=Scenario)

    @model_validator(mode='after')
    def unique_quotes(self):
        if len({q.id for q in self.quotes}) != len(self.quotes):
            raise ValueError('Duplicate quote IDs')
        return self

class ExtractRequest(Strict):
    text: str = Field(min_length=1, max_length=2000)

class ReplanRequest(Strict):
    previous_id: str = Field(pattern='^[a-f0-9]{32}$')
    previous_plan: Literal['economy', 'balanced', 'performance', 'resilient'] = 'balanced'
    request: PlanRequest
    locked: dict[str, int] = Field(default_factory=dict, max_length=100)

    @model_validator(mode='after')
    def positive_locks(self):
        if any((v < 1 or v > 150 for v in self.locked.values())):
            raise ValueError('Locked quantities must be 1–150')
        return self
