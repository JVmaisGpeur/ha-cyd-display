from dataclasses import dataclass, field


@dataclass
class ZeroconfServiceInfo:
    host: str
    port: int | None
    hostname: str
    properties: dict = field(default_factory=dict)
