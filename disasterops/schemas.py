from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .config import Phone

Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=40,
        pattern=r"^[a-zA-Z0-9_-]+$",
    ),
]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=(
            r"^[A-Za-z0-9_%+'-]+(\.[A-Za-z0-9_%+'-]+)*"
            r"@([A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,63}$"
        ),
    ),
]
LinkSecret = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{43}$")]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Accuracy = Annotated[float, Field(ge=0, le=100000, allow_inf_nan=False)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    # Citizens use email. Staff and accounts created before email signup use a username.
    email: Email | None = None
    username: Username | None = None
    password: Annotated[str, Field(min_length=1, max_length=128)]

    @model_validator(mode="after")
    def validate_identity(self):
        if (self.email is None) == (self.username is None):
            raise ValueError("Provide either an email or a username")
        return self


class Register(Input):
    email: Email
    password: Password
    phone: Phone | None = None


class Operator(Input):
    username: Username
    password: Password


class LinkToken(Input):
    token: LinkSecret


class LinkAccept(LinkToken):
    password: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    share: bool


class Position(Input):
    latitude: Latitude
    longitude: Longitude
    accuracy_meters: Accuracy | None = None


class SOS(Input):
    request_id: UUID
    source: Literal["BUTTON", "SHAKE_DEVICE"] = "BUTTON"
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    accuracy_meters: Accuracy | None = None
    battery_percentage: Annotated[int, Field(ge=0, le=100)] | None = None
    message: Annotated[str, Field(max_length=2000, pattern=r"^[^\x00]*$")] | None = None

    @model_validator(mode="after")
    def validate_location(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Provide both coordinates or neither")
        if self.latitude is None and self.accuracy_meters is not None:
            raise ValueError("Accuracy requires coordinates")
        return self


class Safety(Input):
    status: Literal["SAFE", "NEEDS_HELP"]


class OpenIncident(Input):
    report_id: UUID


class Assign(Input):
    responder_username: Username | None = None
    team_id: UUID | None = None
    priority_rank: Annotated[int, Field(ge=1, le=5)] = 1

    @model_validator(mode="after")
    def validate_target(self):
        if (self.responder_username is None) == (self.team_id is None):
            raise ValueError("Provide either responder_username or team_id")
        return self


class TeamCreate(Input):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[^\x00]+$"
        ),
    ]
    unit_type: Literal["GENERAL", "AMBULANCE", "BOAT", "MEDICAL", "SEARCH"] = "GENERAL"
    team_email: Email | None = None
    team_username: Username | None = None
    team_password: Password | None = None
    member_usernames: list[Username] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_team_credentials(self):
        if (self.team_username is None) != (self.team_password is None):
            raise ValueError("Provide both team_username and team_password")
        return self


class TeamUpdate(Input):
    status: Literal["AVAILABLE", "DEPLOYED", "OFF_DUTY"] | None = None
    unit_type: Literal["GENERAL", "AMBULANCE", "BOAT", "MEDICAL", "SEARCH"] | None = None


class TeamMemberAdd(Input):
    username: Username


class PriorityUpdate(Input):
    priority_rank: Annotated[int, Field(ge=1, le=5)]


class EmailUpdate(Input):
    email: Email


class OrgRegister(Input):
    organization_name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=2, max_length=120, pattern=r"^[^\x00]+$"
        ),
    ]
    org_type: Literal["GOVERNMENT", "NGO", "PRIVATE_MEDICAL", "VOLUNTEER"] = "NGO"
    email: Email
    username: Username
    password: Password


class ShareRequest(Input):
    report_id: UUID


class ShareSubmit(Input):
    token: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{43}$")]
    latitude: Latitude
    longitude: Longitude
    accuracy_meters: Accuracy | None = None


class GatewaySMS(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=12000)]
    sender: Annotated[str, Field(min_length=1, max_length=32)] | None = None
    phoneNumber: Annotated[str, Field(min_length=1, max_length=32)] | None = None


class GatewayEvent(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=128, pattern=r"^[^\x00]+$")]
    event: Literal["sms:received"]
    payload: GatewaySMS
