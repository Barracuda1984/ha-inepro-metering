"""Button platform for inepro Metering."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import IneproConfigEntry, IneproCoordinator

# Writes go one at a time through the coordinator's client lock
PARALLEL_UPDATES = 1

RESET_DESCRIPTION = ButtonEntityDescription(
    key="reset_resettable_energy",
    translation_key="reset_resettable_energy",
    entity_category=EntityCategory.CONFIG,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IneproConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the reset button if the meter has a resettable counter."""
    coordinator = entry.runtime_data
    if coordinator.model.reset_register is not None:
        async_add_entities([IneproResetButton(coordinator, RESET_DESCRIPTION)])


class IneproResetButton(CoordinatorEntity[IneproCoordinator], ButtonEntity):
    """Zero the meter's resettable energy counter (billing registers stay)."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: IneproCoordinator, description: ButtonEntityDescription
    ) -> None:
        """Initialise the button."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial_number}_{description.key}"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        """Write 0 to the counter, then poll so the sensor shows it at once."""
        try:
            await self.coordinator.client.reset_energy_counter()
        except Exception as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="reset_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.coordinator.async_request_refresh()
