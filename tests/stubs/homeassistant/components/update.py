from enum import IntFlag, StrEnum


class UpdateDeviceClass(StrEnum):
    FIRMWARE = "firmware"


class UpdateEntityFeature(IntFlag):
    INSTALL = 1
    SPECIFIC_VERSION = 2
    PROGRESS = 4
    BACKUP = 8
    RELEASE_NOTES = 16


class UpdateEntity:
    def async_write_ha_state(self):
        self.written = getattr(self, "written", 0) + 1

    @property
    def in_progress(self):
        return getattr(self, "_attr_in_progress", False)
