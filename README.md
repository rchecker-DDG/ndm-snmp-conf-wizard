# ndm-snmp-conf-wizard

An interactive terminal wizard that interviews you about one SNMP target and emits
a valid Datadog [Network Device Monitoring](https://docs.datadoghq.com/network_monitoring/devices/setup)
(NDM) `conf.yaml` — the file the Datadog Agent's SNMP check reads. It walks you
through deployment mode, SNMP version and credentials, tagging, interface
overrides, and collection toggles, validates your answers, then writes a
self-documenting `conf.yaml` (with inline comments) to the current directory and
echoes it to the screen.

## Quick start

```bash
python3 snmp_conf_wizard.py        # run the interview
python3 snmp_conf_wizard.py --help # usage
```

- Requires **Python 3.7+**.
- **No third-party dependencies** — standard library only (no PyYAML; the YAML is
  emitted via controlled templating so comments and formatting are exact).
- Press **Enter** to accept the `[default]` shown for any question. **Ctrl-C**
  cancels cleanly without writing a file.

## What it asks

1. Deployment mode — single device (`ip_address`) or subnet autodiscovery (`network_address`).
2. SNMP version (1/2/3) — v1/v2c asks for a community string; v3 asks for the full
   USM credential block (`user`, `authProtocol`/`authKey`, `privProtocol`/`privKey`,
   optional context).
3. Loader (`core` default).
4. `use_device_id_as_hostname`, profile, device tags.
5. `interface_configs` (speed overrides, interface tags, disable).
6. Toggles — `collect_topology`, `collect_vpn`, `ping`.
7. Autodiscovery extras (subnet mode only) and gated advanced options.

It validates as it goes: required fields can't be blank, `ip_address` and
`network_address` are mutually exclusive, and v3 requires at least a `user`.

## Loader: core vs python

The wizard defaults to `loader: core` (the recommended Go collector). If you pick a
**python-only** option — currently the `3DES` privacy protocol — it warns you and
automatically switches the file to `loader: python`, flagging it with a comment so
the resulting config is internally consistent.

## Where the file goes

```
/etc/datadog-agent/conf.d/snmp.d/conf.yaml
```

Then restart the Agent (`sudo systemctl restart datadog-agent`, or your platform's
equivalent).

## References

- Upstream field reference: [`conf.yaml.example`](https://github.com/DataDog/integrations-core/blob/master/snmp/datadog_checks/snmp/data/conf.yaml.example)
- Datadog NDM setup docs: https://docs.datadoghq.com/network_monitoring/devices/setup

## Ready-made examples

For a library of complete, annotated sample configs (v2c, v3 authPriv,
autodiscovery, interface manipulation, tagging, and a full-capability reference),
see the companion repo
[`ndm-snmp-configs`](https://github.com/rchecker-DDG/ndm-snmp-configs).
