# Pylontech Serial Integration for Home Assistant

<!-- ha-marketplace:exclude-start -->
[![Open Marketplace Repository on My HA](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ArnyminerZ&repository=ha-pylon-integration&category=integration)
[![Add Integration to My HA](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pylontech_serial)
<!-- ha-marketplace:exclude-end -->

Connect your Pylontech US2000/US3000 battery stack directly to Home Assistant using a USB-to-RS232/RS485 cable.

## Features
- **Direct Serial Connection**: Reads battery data directly from the Console port.
- **Home Assistant Native**: No MQTT or Docker containers required.
- **Energy Dashboard Ready**: Includes calculated Energy (kWh) sensors for proper dashboard Integration.
- **Per-Battery Monitoring**: Voltage, Min/Max Cell Voltage, Cell Voltage Difference, Min/Max Cell Temperature, Current, SOC, Remaining Capacity (Ah), Nominal Capacity/Energy, Temperature, Status, and voltage/current/temperature protection states for each module.
- **Stack Overview**: Lowest and highest cell voltage and temperature across the whole stack, the total Remaining Capacity (Ah, sum of all modules), plus the BMS max charge and discharge current limits.
- **Cell Imbalance**: The Cell Voltage Difference sensors (per battery and for the whole stack) are calculated by the integration as max cell voltage minus min cell voltage, in mV. The BMS does not report this value itself.
- **Individual Cell Voltages**: Each battery's Cell Voltage Difference sensor has a `cell_voltages` attribute: a list with the voltage of every cell, in volts, in cell order (e.g. `[3.338, 3.339, ...]`). It comes from the `bat <id>` command the integration already sends, so it adds no extra serial traffic. Use it in templates such as `{{ state_attr('sensor.pylontech_battery_1_cell_voltage_difference', 'cell_voltages') }}` (adjust the entity ID to yours).
- **Automatic Capacity Detection**: The setup checks that the device is a Pylontech battery and reads each module's capacity, used to compute stored energy.
- **Diagnostics & Raw Data**: Track system health (SOH), cycle count, firmware version, and view raw serial responses for debugging.
- **Time Synchronization**: Automatically or manually sync Home Assistant's time with your BMS internal clock.
- **Custom Commands**: Send arbitrary raw serial commands directly to the BMS using the built-in Home Assistant service.

> [!WARNING]
> **Disclaimer:** This integration interacts directly with your hardware. Incorrect configuration or usage could potentially cause damage to your batteries or connected devices. The creators and contributors of this integration take **no responsibility** for any damage, data loss, or other issues that may arise from using this software. Use at your own risk.

> [!IMPORTANT]
> This integration is not affiliated with or endorsed by Pylontech.
> It is a completely independent project, backed up by the community, and based on official documentation, commands, and reverse engineering.

> [!NOTE]
> **USB Auto-Discovery**: Currently, **only** the Prolic PL2303 scanner (VID `067B`, PID `2303`) is supported for auto-discovery. If you have a different adapter, it will not be automatically detected, but you can still manually select the port during configuration.
>
> To add auto-discovery support for your device, please see [CONTRIBUTING.md](CONTRIBUTING.md).

> [!NOTE]
> **Disclaimer:** this project has been generated mainly by AI. Even though it has been reviewed and tested by a professional programmer, I feel like it's important to disclose this fact.

<!-- ha-marketplace:exclude-start -->
## Installation

### Via the Marketplace (Recommended)

Starting with Home Assistant **2026.11**, HACS is called the **Marketplace**.

[![Open Marketplace Repository on My HA](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ArnyminerZ&repository=ha-pylon-integration&category=integration)

1.  Ensure you have the [Marketplace](https://hacs.xyz/) (HACS) installed.
2.  Go to **Marketplace > Integrations**.
3.  Click the **3 dots** (top right) > **Custom repositories**.
4.  Add the URL of this repository.
5.  Category: **Integration**.
6.  Click **Add**, then find and install **Pylontech Serial**.
7.  Restart Home Assistant.

> [!NOTE]
> **Home Assistant earlier than 2026.11:** the Marketplace is named **HACS** there. Follow the same steps, using **HACS > Integrations** in step 2.

### Manual Installation

1. **Locate your configuration directory**: Find your Home Assistant `config` folder (where `configuration.yaml` lives).
2. **Create custom_components**: If it doesn't exist, create a folder named `custom_components` inside your `config` folder.
3. **Copy files**: Copy the `pylontech_serial` folder from `custom_components/` in this repository to your Home Assistant's `custom_components/` folder.
   - Resulting path: `/config/custom_components/pylontech_serial/`
4. **Restart Home Assistant**: This is crucial for HA to recognize the new component.
<!-- ha-marketplace:exclude-end -->

## Configuration

[![Add Integration to My HA](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=pylontech_serial)

1. Connect your Pylontech battery to the machine running Home Assistant via USB.
2. In Home Assistant, go to **Settings** > **Devices & Services**.
3. Click **+ ADD INTEGRATION** in the bottom right.
4. Search for **Pylontech Serial**.
5. Select your Serial Port from the list.
6. Configure the Baud Rate (Default 115200) and Poll Interval (Default 15 seconds) if needed.
7. Click **Submit**.

### Battery Capacity
Nothing to configure: when you add the integration, a progress screen talks to the battery, checks that it is a valid Pylontech device and reads the capacity of each module (e.g. `48V/50AH` = 2.4 kWh). The detected values are saved in the config entry and refreshed from the module on every start; 2.4 kWh is only assumed if a module reports nothing. The old per-module *Capacity* number entities are removed automatically on upgrade.

### Hardware Configuration
Ensure your battery DIP switches are configured correctly for communication. For US2000/US3000, **all DIP switches OFF** selects the default baud rate of **115200**.

![DIP Switches](img/dip-switches.jpg)
*Pylontech US2000 with all DIP switches OFF*

## Energy Dashboard Setup

To track your battery usage in the Energy Dashboard:

1. Go to **Settings** > **Dashboards** > **Energy**.
2. Find the **Battery Systems** section and click **Add Battery System**.
3. For **Energy going in to the battery**, select: `sensor.pylontech_stack_system_energy_charged`
4. For **Energy coming out of the battery**, select: `sensor.pylontech_stack_system_energy_discharged`
5. Click **Save**.

## Troubleshooting
- **No data?**: Check that the correct serial port is selected and that the cable is plugged into the **Console** port of the Master battery (not CAN/RS485 unless using a specific adapter).
- **Permissions**: If running Home Assistant Core in Docker (not OS), ensure the device is passed through (`--device /dev/ttyUSB0`).
- **Reporting a problem**: Open **Settings → Devices & services → Pylontech Serial → ⋮ → Download diagnostics** and attach the file to your issue. It contains the last raw response of every command (`pwr`, `info`, `bat`, `stat`, `time`), what the integration could and could not parse from each, and the measurements. Serial numbers (barcodes) and the serial port path are removed before the file is created; check the file before sharing it if you are unsure.
