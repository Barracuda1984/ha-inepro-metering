"""Sensor platform for inepro Metering."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfApparentPower,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfReactiveEnergy,
    UnitOfReactivePower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import TARIFF_MAP, TARIFF_OPTIONS
from .coordinator import IneproConfigEntry, IneproCoordinator

PARALLEL_UPDATES = 0

_PHASES = ("l1", "l2", "l3")


def _with_phases(
    base: SensorEntityDescription, *, phases_enabled: bool = True
) -> list[SensorEntityDescription]:
    """Return the total description plus one per phase (translation_key + _l1..)."""
    result = [base]
    for phase in _PHASES:
        result.append(
            SensorEntityDescription(
                key=f"{base.key}_{phase}",
                translation_key=f"{base.translation_key}_{phase}",
                device_class=base.device_class,
                state_class=base.state_class,
                native_unit_of_measurement=base.native_unit_of_measurement,
                suggested_unit_of_measurement=base.suggested_unit_of_measurement,
                suggested_display_precision=base.suggested_display_precision,
                entity_registry_enabled_default=(
                    phases_enabled and base.entity_registry_enabled_default
                ),
            )
        )
    return result


def _energy(
    key: str, *, reactive: bool = False, enabled: bool = True
) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=(
            SensorDeviceClass.REACTIVE_ENERGY if reactive else SensorDeviceClass.ENERGY
        ),
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=(
            UnitOfReactiveEnergy.KILO_VOLT_AMPERE_REACTIVE_HOUR
            if reactive
            else UnitOfEnergy.KILO_WATT_HOUR
        ),
        suggested_display_precision=2,
        entity_registry_enabled_default=enabled,
    )


def _energy_group(
    prefix: str, *, reactive: bool = False, enabled: bool = True
) -> list[SensorEntityDescription]:
    """Total, T1, T2 and per-phase counters for one energy direction."""
    keys = [prefix, f"{prefix}_t1", f"{prefix}_t2", *(f"{prefix}_{p}" for p in _PHASES)]
    return [
        # Tariff totals follow the group; per-phase counters are off by default
        _energy(k, reactive=reactive, enabled=enabled and not k.endswith(_PHASES))
        for k in keys
    ]


SENSOR_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    *_with_phases(
        SensorEntityDescription(
            key="voltage",
            translation_key="voltage",
            device_class=SensorDeviceClass.VOLTAGE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfElectricPotential.VOLT,
            suggested_display_precision=1,
        )
    ),
    SensorEntityDescription(
        key="frequency",
        translation_key="frequency",
        device_class=SensorDeviceClass.FREQUENCY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        suggested_display_precision=2,
    ),
    *_with_phases(
        SensorEntityDescription(
            key="current",
            translation_key="current",
            device_class=SensorDeviceClass.CURRENT,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
            suggested_display_precision=2,
        )
    ),
    *_with_phases(
        SensorEntityDescription(
            key="active_power",
            translation_key="active_power",
            device_class=SensorDeviceClass.POWER,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfPower.KILO_WATT,
            suggested_unit_of_measurement=UnitOfPower.WATT,
            suggested_display_precision=0,
        )
    ),
    *_with_phases(
        SensorEntityDescription(
            key="reactive_power",
            translation_key="reactive_power",
            device_class=SensorDeviceClass.REACTIVE_POWER,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfReactivePower.KILO_VOLT_AMPERE_REACTIVE,
            suggested_unit_of_measurement=UnitOfReactivePower.VOLT_AMPERE_REACTIVE,
            suggested_display_precision=0,
            entity_registry_enabled_default=False,
        )
    ),
    *_with_phases(
        SensorEntityDescription(
            key="apparent_power",
            translation_key="apparent_power",
            device_class=SensorDeviceClass.APPARENT_POWER,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfApparentPower.KILO_VOLT_AMPERE,
            suggested_unit_of_measurement=UnitOfApparentPower.VOLT_AMPERE,
            suggested_display_precision=0,
            entity_registry_enabled_default=False,
        )
    ),
    *_with_phases(
        SensorEntityDescription(
            key="power_factor",
            translation_key="power_factor",
            device_class=SensorDeviceClass.POWER_FACTOR,
            state_class=SensorStateClass.MEASUREMENT,
            suggested_display_precision=2,
        ),
        phases_enabled=False,
    ),
    *_energy_group("total_active_energy"),
    *_energy_group("import_active_energy"),
    *_energy_group("export_active_energy"),
    # "Resettable day counter" in the register list. It only resets from the
    # meter's buttons or a Modbus write, so it usually counts since manufacture.
    # TOTAL_INCREASING treats a reset to 0 as a new cycle.
    _energy("resettable_energy"),
    *_energy_group("total_reactive_energy", reactive=True, enabled=False),
    *_energy_group("import_reactive_energy", reactive=True, enabled=False),
    *_energy_group("export_reactive_energy", reactive=True, enabled=False),
    SensorEntityDescription(
        key="tariff",
        translation_key="tariff",
        device_class=SensorDeviceClass.ENUM,
        options=TARIFF_OPTIONS,
    ),
)

# Diagnostic sensors from the information block (read once at setup)
INFO_DESCRIPTIONS: tuple[SensorEntityDescription, ...] = (
    SensorEntityDescription(
        key="modbus_id",
        translation_key="modbus_id",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    SensorEntityDescription(
        key="baud_rate",
        translation_key="baud_rate",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IneproConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for the meter's register map."""
    coordinator = entry.runtime_data
    available = {reg.key for reg in coordinator.model.poll_registers}
    entities: list[SensorEntity] = [
        IneproSensor(coordinator, desc)
        for desc in SENSOR_DESCRIPTIONS
        if desc.key in available
    ]
    entities += [
        IneproInfoSensor(coordinator, desc)
        for desc in INFO_DESCRIPTIONS
        if desc.key in coordinator.info
    ]
    async_add_entities(entities)


class IneproSensor(CoordinatorEntity[IneproCoordinator], SensorEntity):
    """A measured value polled from the meter."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: IneproCoordinator, description: SensorEntityDescription
    ) -> None:
        """Initialise the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.serial_number}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> float | str | None:
        """Return the decoded register value."""
        value = self.coordinator.data.get(self.entity_description.key)
        if self.entity_description.key == "tariff":
            return TARIFF_MAP.get(value)
        return value


class IneproInfoSensor(IneproSensor):
    """A static value from the meter information block."""

    @property
    def native_value(self) -> int | None:
        """Return the value read at setup."""
        return self.coordinator.info.get(self.entity_description.key)
