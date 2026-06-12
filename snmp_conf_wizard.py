#!/usr/bin/env python3
"""Interactive builder for a Datadog NDM SNMP ``conf.yaml``.

This is a single-file, standard-library-only CLI. It interviews you about one
SNMP target (a single device or an autodiscovered subnet), validates your
answers, then writes a valid ``conf.yaml`` to the current directory and echoes
it to the terminal. The output carries the same inline ``#`` comments as the
companion sample library so the generated file is self-documenting.

The file the wizard produces belongs in::

    /etc/datadog-agent/conf.d/snmp.d/conf.yaml

after which you restart the Datadog Agent.

Field reference: the upstream conf.yaml.example at
https://github.com/DataDog/integrations-core/blob/master/snmp/datadog_checks/snmp/data/conf.yaml.example

Usage::

    python3 snmp_conf_wizard.py          # run the interview
    python3 snmp_conf_wizard.py --help   # show this help

No third-party dependencies. Python 3.7+.
"""

import sys

OUTPUT_FILE = "conf.yaml"

# Valid choices, straight from the field reference. Anything python-only is
# flagged so we can auto-switch the loader and warn the user.
AUTH_PROTOCOLS = ["MD5", "SHA", "SHA224", "SHA256", "SHA384", "SHA512"]
PRIV_PROTOCOLS = ["DES", "AES", "AES192", "AES192C", "AES256", "AES256C", "3DES"]
PYTHON_ONLY_PRIV = {"3DES"}  # 3DES privacy is only supported by the python loader


# --------------------------------------------------------------------------- #
# Prompt helpers
# --------------------------------------------------------------------------- #
def ask(prompt, default=None, required=False, allow_blank_default=True):
    """Ask a free-text question. Shows [default] and accepts Enter to take it."""
    suffix = " [{}]".format(default) if default not in (None, "") else ""
    while True:
        raw = input("{}{}: ".format(prompt, suffix)).strip()
        if raw == "":
            if default not in (None, ""):
                return default
            if required:
                print("  ! This field is required — please enter a value.")
                continue
            if allow_blank_default:
                return ""
        return raw


def ask_bool(prompt, default=True):
    """Yes/no question. Returns a bool."""
    hint = "Y/n" if default else "y/N"
    while True:
        raw = input("{} [{}]: ".format(prompt, hint)).strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  ! Please answer y or n.")


def ask_int(prompt, default):
    """Integer question with a default. Re-asks on non-integer input."""
    while True:
        raw = input("{} [{}]: ".format(prompt, default)).strip()
        if raw == "":
            return default
        try:
            return int(raw)
        except ValueError:
            print("  ! Please enter a whole number.")


def ask_choice(prompt, choices, default):
    """Pick one value from ``choices`` (case-insensitive). Enter takes default."""
    joined = ", ".join(choices)
    while True:
        raw = input("{} ({}) [{}]: ".format(prompt, joined, default)).strip()
        if raw == "":
            return default
        for c in choices:
            if raw.lower() == c.lower():
                return c
        print("  ! Choose one of: {}".format(joined))


def yaml_scalar(value):
    """Render a string as a YAML-safe scalar, single-quoting when needed."""
    text = str(value)
    if text == "":
        return "''"
    specials = set(":#{}[],&*!|>'\"%@`")
    needs_quote = (
        text[0] in specials
        or text[0] in "-? "
        or text[-1] == " "
        or any(ch in specials for ch in text)
    )
    if needs_quote:
        return "'{}'".format(text.replace("'", "''"))
    return text


# --------------------------------------------------------------------------- #
# Interview sections — each returns plain data into the ``cfg`` dict
# --------------------------------------------------------------------------- #
def ask_mode(cfg):
    print("\n=== Deployment mode ===")
    print("  1) single device    -> ip_address")
    print("  2) subnet autodiscovery -> network_address")
    choice = ask_choice("Mode", ["1", "2"], "1")
    cfg["mode"] = "single" if choice == "1" else "subnet"
    if cfg["mode"] == "single":
        cfg["ip_address"] = ask("Device IP address (ip_address)", required=True)
    else:
        cfg["network_address"] = ask(
            "Subnet in CIDR notation, e.g. 10.0.0.0/24 (network_address)",
            required=True,
        )


def ask_version_and_auth(cfg):
    print("\n=== SNMP version & authentication ===")
    cfg["snmp_version"] = ask_choice("SNMP version", ["1", "2", "3"], "2")
    if cfg["snmp_version"] in ("1", "2"):
        cfg["community_string"] = ask(
            "Community string (community_string)", required=True
        )
    else:
        # v3: at minimum a user is required.
        cfg["user"] = ask("v3 user / security name (user)", required=True)
        cfg["authProtocol"] = ask_choice("authProtocol", AUTH_PROTOCOLS, "SHA256")
        cfg["authKey"] = ask("authKey (authentication passphrase)", required=True)
        cfg["privProtocol"] = ask_choice("privProtocol", PRIV_PROTOCOLS, "AES256")
        cfg["privKey"] = ask("privKey (privacy passphrase)", required=True)
        ctx = ask("context_name (optional, Enter to skip)")
        if ctx:
            cfg["context_name"] = ctx
        eng = ask("context_engine_id (optional, Enter to skip)")
        if eng:
            cfg["context_engine_id"] = eng


def ask_loader(cfg):
    print("\n=== Loader ===")
    print("  core   = the recommended Go collector")
    print("  python = the legacy collector (needed only for python-only options)")
    cfg["loader"] = ask_choice("loader", ["core", "python"], "core")

    # Auto-switch + warn if a python-only option was chosen.
    if cfg.get("privProtocol") in PYTHON_ONLY_PRIV and cfg["loader"] != "python":
        print(
            "  ! privProtocol '{}' is python-only. Switching loader to "
            "'python'.".format(cfg["privProtocol"])
        )
        cfg["loader"] = "python"


def ask_use_device_id(cfg):
    print("\n=== Hostname behavior ===")
    print(
        "  use_device_id_as_hostname reports the device under its NDM device id.\n"
        "  Keep it true so custom device tags bind reliably to the device."
    )
    cfg["use_device_id_as_hostname"] = ask_bool(
        "Set use_device_id_as_hostname?", default=True
    )


def ask_profile(cfg):
    print("\n=== Profile ===")
    prof = ask(
        "profile name, e.g. cisco-nexus (optional, Enter to auto-detect)"
    )
    if prof:
        cfg["profile"] = prof


def ask_tags(cfg):
    print("\n=== Device-level tags ===")
    print("  Enter key:value pairs, e.g. site:nyc. Blank line to finish.")
    tags = []
    while True:
        t = ask("  tag (key:value)")
        if t == "":
            break
        if ":" not in t:
            print("    ! Use key:value form.")
            continue
        tags.append(t)
    if tags:
        cfg["tags"] = tags


def ask_interface_configs(cfg):
    print("\n=== Interface configs ===")
    if not ask_bool("Add interface_configs entries?", default=False):
        return
    entries = []
    while True:
        print("  -- new interface entry --")
        match_field = ask_choice("  match_field", ["name", "index"], "name")
        match_value = ask("  match_value (case-sensitive)", required=True)
        entry = {"match_field": match_field, "match_value": match_value}

        in_speed = ask("  in_speed in bits/sec (optional, Enter to skip)")
        if in_speed:
            entry["in_speed"] = in_speed
        out_speed = ask("  out_speed in bits/sec (optional, Enter to skip)")
        if out_speed:
            entry["out_speed"] = out_speed

        iface_tags = []
        print("    interface tags (key:value, blank to finish):")
        while True:
            t = ask("    iface tag")
            if t == "":
                break
            iface_tags.append(t)
        if iface_tags:
            entry["tags"] = iface_tags

        if ask_bool("  disabled (stop monitoring this interface)?", default=False):
            entry["disabled"] = True

        entries.append(entry)
        if not ask_bool("Add another interface entry?", default=False):
            break
    if entries:
        cfg["interface_configs"] = entries


def ask_toggles(cfg):
    print("\n=== Collection toggles ===")
    cfg["collect_topology"] = ask_bool(
        "collect_topology (LLDP/CDP)?", default=True
    )
    cfg["collect_vpn"] = ask_bool("collect_vpn?", default=False)

    if ask_bool("Enable ping (ICMP reachability)?", default=False):
        ping = {"enabled": True}
        ping["count"] = ask_int("  ping count", 4)
        ping["timeout"] = ask_int("  ping timeout (ms)", 3000)
        ping["interval"] = ask_int("  ping interval between packets (ms)", 10)
        ping["use_raw_socket"] = ask_bool(
            "  linux.use_raw_socket (needs CAP_NET_RAW/root)?", default=False
        )
        cfg["ping"] = ping


def ask_autodiscovery(cfg):
    if cfg["mode"] != "subnet":
        return
    print("\n=== Autodiscovery extras ===")
    cfg["discovery_interval"] = ask_int(
        "discovery_interval (seconds between sweeps)", 3600
    )
    ignored = []
    print("  ignored_ip_addresses (blank line to finish):")
    while True:
        ip = ask("  ignore IP")
        if ip == "":
            break
        ignored.append(ip)
    if ignored:
        cfg["ignored_ip_addresses"] = ignored
    cfg["workers"] = ask_int("workers (collection workers)", 5)
    # discovery_workers is core-only; only offer it on the core loader.
    if cfg["loader"] == "core":
        cfg["discovery_workers"] = ask_int(
            "discovery_workers (core-only, discovery/probe workers)", 2
        )


def ask_advanced(cfg):
    print("\n=== Advanced options ===")
    if not ask_bool("Configure advanced options?", default=False):
        return
    cfg["port"] = ask_int("port", 161)
    cfg["timeout"] = ask_int("timeout (seconds)", 5)
    cfg["retries"] = ask_int("retries", 3)
    cfg["oid_batch_size"] = ask_int("oid_batch_size", 10)
    # min_collection_interval is core-only at init_config; offer it accordingly.
    if cfg["loader"] == "core":
        cfg["min_collection_interval"] = ask_int(
            "min_collection_interval (core-only, seconds)", 60
        )


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate(cfg):
    """Final cross-field validation. Returns a list of error strings."""
    errors = []
    has_ip = bool(cfg.get("ip_address"))
    has_net = bool(cfg.get("network_address"))
    if has_ip == has_net:
        errors.append(
            "Exactly one of ip_address / network_address must be set "
            "(they are mutually exclusive)."
        )
    if cfg["snmp_version"] in ("1", "2") and not cfg.get("community_string"):
        errors.append("v1/v2c requires a community_string.")
    if cfg["snmp_version"] == "3" and not cfg.get("user"):
        errors.append("v3 requires at least a user.")
    return errors


# --------------------------------------------------------------------------- #
# YAML emission (controlled string templating — comments are exact)
# --------------------------------------------------------------------------- #
def render_yaml(cfg):
    L = []  # lines
    L.append("# NDM SNMP conf.yaml — generated by snmp_conf_wizard.py")
    L.append("# Drop in /etc/datadog-agent/conf.d/snmp.d/conf.yaml, then restart the Agent.")
    L.append("")
    L.append("init_config:")
    note = "core (Go) collector — recommended" if cfg["loader"] == "core" \
        else "python (legacy) collector — required for python-only options"
    L.append("  loader: {}                  # {}".format(cfg["loader"], note))
    L.append(
        "  use_device_id_as_hostname: {}   # report under the NDM device id".format(
            str(cfg["use_device_id_as_hostname"]).lower()
        )
    )
    if "oid_batch_size" in cfg:
        L.append("  oid_batch_size: {}".format(cfg["oid_batch_size"]))
    if "min_collection_interval" in cfg:
        L.append(
            "  min_collection_interval: {}   # core-only: seconds between runs".format(
                cfg["min_collection_interval"]
            )
        )
    if "ping" in cfg:
        p = cfg["ping"]
        L.append("  ping:")
        L.append("    enabled: true")
        L.append("    count: {}".format(p["count"]))
        L.append("    timeout: {}                 # ms".format(p["timeout"]))
        L.append("    interval: {}                # ms between packets".format(p["interval"]))
        L.append("    linux:")
        L.append(
            "      use_raw_socket: {}      # true needs CAP_NET_RAW / root".format(
                str(p["use_raw_socket"]).lower()
            )
        )
    L.append("")
    L.append("instances:")

    # Connection
    if cfg.get("ip_address"):
        L.append(
            "  - ip_address: {}        # single device; mutually exclusive with network_address".format(
                yaml_scalar(cfg["ip_address"])
            )
        )
    else:
        L.append(
            "  - network_address: {}   # CIDR autodiscovery; mutually exclusive with ip_address".format(
                yaml_scalar(cfg["network_address"])
            )
        )
    if "port" in cfg:
        L.append("    port: {}".format(cfg["port"]))
    L.append("    snmp_version: {}".format(cfg["snmp_version"]))
    if "timeout" in cfg:
        L.append("    timeout: {}                  # seconds".format(cfg["timeout"]))
    if "retries" in cfg:
        L.append("    retries: {}".format(cfg["retries"]))

    # Auth
    if cfg["snmp_version"] in ("1", "2"):
        L.append(
            "    community_string: {}   # v1/v2c read community".format(
                yaml_scalar(cfg["community_string"])
            )
        )
    else:
        L.append("    user: {}             # v3 USM security name".format(yaml_scalar(cfg["user"])))
        L.append("    authProtocol: {}".format(cfg["authProtocol"]))
        L.append("    authKey: {}".format(yaml_scalar(cfg["authKey"])))
        priv_note = "  # python-only" if cfg["privProtocol"] in PYTHON_ONLY_PRIV else ""
        L.append("    privProtocol: {}{}".format(cfg["privProtocol"], priv_note))
        L.append("    privKey: {}".format(yaml_scalar(cfg["privKey"])))
        if "context_name" in cfg:
            L.append("    context_name: {}".format(yaml_scalar(cfg["context_name"])))
        if "context_engine_id" in cfg:
            L.append("    context_engine_id: {}".format(yaml_scalar(cfg["context_engine_id"])))

    # Behavior
    if "profile" in cfg:
        L.append("    profile: {}".format(yaml_scalar(cfg["profile"])))
    L.append(
        "    collect_topology: {}   # LLDP/CDP topology".format(
            str(cfg["collect_topology"]).lower()
        )
    )
    L.append(
        "    collect_vpn: {}        # VPN tunnel metrics".format(
            str(cfg["collect_vpn"]).lower()
        )
    )

    # Autodiscovery extras
    if cfg.get("network_address"):
        if "ignored_ip_addresses" in cfg:
            L.append("    ignored_ip_addresses:")
            for ip in cfg["ignored_ip_addresses"]:
                L.append("      - {}".format(yaml_scalar(ip)))
        if "discovery_interval" in cfg:
            L.append("    discovery_interval: {}   # seconds between sweeps".format(cfg["discovery_interval"]))
        if "workers" in cfg:
            L.append("    workers: {}".format(cfg["workers"]))
        if "discovery_workers" in cfg:
            L.append("    discovery_workers: {}    # core-only".format(cfg["discovery_workers"]))

    # Device tags
    if "tags" in cfg:
        L.append("    tags:                  # instance-wide; device + all metrics")
        for t in cfg["tags"]:
            L.append("      - {}".format(yaml_scalar(t)))

    # Interface configs
    if "interface_configs" in cfg:
        L.append("    interface_configs:")
        for e in cfg["interface_configs"]:
            L.append("      - match_field: {}".format(e["match_field"]))
            L.append("        match_value: {}   # case-sensitive".format(yaml_scalar(e["match_value"])))
            if "in_speed" in e:
                L.append("        in_speed: {}    # inbound bits/sec".format(e["in_speed"]))
            if "out_speed" in e:
                L.append("        out_speed: {}   # outbound bits/sec".format(e["out_speed"]))
            if "tags" in e:
                L.append("        tags:")
                for t in e["tags"]:
                    L.append("          - {}".format(yaml_scalar(t)))
            if e.get("disabled"):
                L.append("        disabled: true   # stop monitoring this interface")

    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def write_output(text):
    import os

    if os.path.exists(OUTPUT_FILE):
        if not ask_bool(
            "\n{} already exists. Overwrite?".format(OUTPUT_FILE), default=False
        ):
            print("Aborted — existing file left untouched.")
            return False
    with open(OUTPUT_FILE, "w") as fh:
        fh.write(text)
    return True


def print_usage():
    print(__doc__)


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main(argv):
    if any(a in ("-h", "--help") for a in argv):
        print_usage()
        return 0

    print("=" * 70)
    print(" Datadog NDM SNMP conf.yaml wizard")
    print(" Press Enter to accept the [default] shown for each question.")
    print("=" * 70)

    cfg = {}
    ask_mode(cfg)
    ask_version_and_auth(cfg)
    ask_loader(cfg)
    ask_use_device_id(cfg)
    ask_profile(cfg)
    ask_tags(cfg)
    ask_interface_configs(cfg)
    ask_toggles(cfg)
    ask_autodiscovery(cfg)
    ask_advanced(cfg)

    errors = validate(cfg)
    if errors:
        print("\n! Cannot generate config — fix the following:")
        for e in errors:
            print("  - {}".format(e))
        return 1

    text = render_yaml(cfg)
    print("\n" + "=" * 70)
    print(" Generated conf.yaml")
    print("=" * 70)
    print(text)

    if write_output(text):
        print(
            "Wrote {} — drop it in /etc/datadog-agent/conf.d/snmp.d/ and "
            "restart the Agent.".format(OUTPUT_FILE)
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. No file written.")
        sys.exit(130)
