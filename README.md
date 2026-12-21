# UltraZohm CPLD

## Flash the CPLDs

### 1. Install uv (only once)

**Windows** – open PowerShell and run:

```powershell
winget install --id=astral-sh.uv -e
```

**Ubuntu** – open a terminal and run:

```bash
wget -qO- https://astral.sh/uv/install.sh | sh
```

Close the terminal and open a new one.

### 2. Set up the USB driver (only once)

Connect the UltraZohm programmer by USB.

**Windows** – nothing to do yet, continue with step 3.

**Ubuntu** – run this, then unplug the USB cable and plug it in again:

```bash
uvx --managed-python -p 3.12 ultrazohm-cpld-user@latest setup_drivers
```

### 3. Start the programmer

Windows and Ubuntu:

```
uvx --managed-python -p 3.12 ultrazohm-cpld-user@latest programmer_gui
```

- **Windows, first time only:** click **Setup drivers** and accept the prompts.
- Click **Download**.

![Click Setup drivers (Windows, first time only), then Download](docs/images/flash/1-start.png)

### 4. Download the firmware

Tick **Include testing prereleases**, then click **Download & select**.

![Tick the checkbox, then click Download & select](docs/images/flash/2-download.png)

### 5. Flash

1. Release: select `heartbeat_cvg`.
2. S3C: select `s3c_heartbeat`.
3. D1 to D5: select the program that matches the card in each slot. The picture is only an example.
4. Switch the UltraZohm to S3C programming (**blue LED on**). Click **Program S3C**, then **Yes**.
5. Switch the UltraZohm to D-slot programming (**green LED on**). Click **Program D-slots**, then **Yes**.

Do not unplug anything while flashing.

![Select the programs, then click Program S3C or Program D-slots](docs/images/flash/3-program.png)

![Click Yes](docs/images/flash/4-confirm.png)

Done when the window shows **Flash programmed, verified and identity readback confirmed.**

---

[User guide](docs/user/index.rst) · [Programs](docs/releases.rst) · [HDL development](docs/developer/hdl.rst) · [Toolchain development](docs/developer/toolchain.rst) · [License](LICENSE) ([scope](LICENSING.md), [third-party](THIRD_PARTY_NOTICES.txt))
