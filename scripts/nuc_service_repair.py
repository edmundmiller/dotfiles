"""Public-source sandboxes; dotfiles, not Pi, admits each service transformation.

Parsing compares the candidate with an independently constructed expression.
It never evaluates model-written Nix, builds it, or grants it release authority.
"""

import hashlib
import re
import subprocess


HEADER = "{ config, pkgs, serial, python, application, ... }: {\n"
HOST = "hosts/nuc/default.nix"
VOICE = "hosts/nuc/note4c-voice.nix"


def block(source, attribute):
    matches = list(re.finditer(r"(?m)^(?P<pad> +)" + re.escape(attribute)
                              + r" = \{\n.*?^(?P=pad)\};", source, re.S))
    if len(matches) != 1:
        raise ValueError("No unique owner-selected service block")
    return matches[0]


def startup_timeout(source):
    units = re.findall(r"(?m)^ +systemd\.services\.([\w-]+) = \{", source)
    if len(units) != 1:
        raise ValueError("No unique always-on service for timeout repair")
    selected = block(source, "systemd.services." + units[0])
    unit = selected.group()
    timeout = list(re.finditer(r"(?m)^( +TimeoutStartSec = )([0-9]+);$", unit))
    types = re.findall(r'\bType\s*=\s*([^;]+);', unit)
    if (len(timeout) != 1 or not 0 < int(timeout[0][2]) < 120
            or not re.search(r'wantedBy = \[ "multi-user.target" \];', unit)
            or any(value.strip() not in ('"simple"', '"exec"') for value in types)):
        raise ValueError("No bounded simple-service startup timeout repair")
    return selected, timeout[0]


def scope(path, source, observation="build-or-activation-failure"):
    """Known mixed-purpose files expose only a service excerpt, never host secrets."""
    if path == HOST:
        if observation != "protected-gatus-change":
            raise ValueError("No protected-dashboard failure evidence")
        selected = block(source, "appleHealthSync").group()
        if "registry" in selected:
            raise ValueError("Dashboard staging already present or not isolated")
        source, observation = HEADER + selected + "\n}", "protected-gatus-change"
    elif path == VOICE:
        if observation != "absent-serial-device":
            raise ValueError("No missing-device failure evidence")
        selected = block(source, "systemd.services.note4c-voice").group()
        if "ExecCondition" in selected or "systemd.paths.note4c-voice" in source:
            raise ValueError("Device gating already present or not isolated")
        source, observation = HEADER + selected + "\n}", "absent-serial-device"
    else:
        # Unknown public service modules get an edit attempt, not a writer.
        if (not re.fullmatch(r"modules/services/(?:[\w-]+/)*[\w-]+\.nix", path)
                or re.search(r"hass|home-assistant|credential|secret|storage|migration|auth", path, re.I)):
            raise ValueError("Source outside the approved sandbox boundary")
        if observation == "service-start-timeout":
            startup_timeout(source)
        else:
            observation = "build-or-activation-failure"
    if len(source.encode()) > 40_000 or re.search(r"https?://|op://|BEGIN .*PRIVATE KEY", source):
        raise ValueError("Source outside the approved sandbox boundary")
    return dict(path=path, source=source, observation=observation)


def parsed(source):
    result = subprocess.run([
        "nix-instantiate", "--store", "dummy://", "--parse", "-",
    ], input=source, text=True, capture_output=True, timeout=10)
    if result.returncode:
        raise ValueError("Source could not be parsed; expression and evaluator output suppressed")
    return result.stdout.strip()


def admit(original, request, proposal):
    """Return owner-generated source, never the model's unrestricted file."""
    if (not isinstance(proposal, dict) or set(proposal) != {"path", "source", "observation"}
            or proposal["path"] != request["path"] or proposal["observation"] != request["observation"]
            or not isinstance(proposal["source"], str) or len(proposal["source"].encode()) > 48_000
            or scope(request["path"], original, request["observation"]) != request):
        raise ValueError("Changed or stale sandbox scope")
    if request["path"] == HOST:
        selected = block(original, "appleHealthSync")
        old = selected.group()
        fixed = old.replace("appleHealthSync = {\n", "appleHealthSync = {\n"
                            + selected["pad"] + "  registry.gatus = null;\n", 1)
        fragment = HEADER + fixed + "\n}"
        name = "defer-dashboard-entry"
    elif request["path"] == VOICE:
        selected = block(original, "systemd.services.note4c-voice")
        old = selected.group()
        boot = selected["pad"] + '  wantedBy = [ "multi-user.target" ];\n'
        if old.count(boot) != 1 or old.count("    serviceConfig = {\n") != 1:
            raise ValueError("Unexpected service structure")
        fixed = old.replace(boot, "", 1).replace("    serviceConfig = {\n",
            '    serviceConfig = {\n      ExecCondition = "${pkgs.coreutils}/bin/test -e ${serial}";\n', 1)
        fixed += '\n\n  systemd.paths.note4c-voice = {\n    wantedBy = [ "multi-user.target" ];\n    pathConfig.PathExists = serial;\n  };'
        fragment = HEADER + fixed + "\n}"
        name = "wait-for-serial-device"
    elif request["observation"] == "service-start-timeout":
        selected, timeout = startup_timeout(original)
        old = selected.group()
        seconds = min(120, max(30, int(timeout[2]) * 2))
        fixed = old[:timeout.start()] + timeout[1] + str(seconds) + ";" + old[timeout.end():]
        fragment = original[:selected.start()] + fixed + original[selected.end():]
        name = "extend-service-start-timeout"
    else:
        raise ValueError("Sandbox attempted; no independent release policy for this edit")
    if parsed(proposal["source"]) != parsed(fragment):
        raise ValueError("Candidate changes more than the admitted service repair")
    result = original[:selected.start()] + fixed + original[selected.end():]
    parsed(result)
    digest = hashlib.sha256(result.encode()).hexdigest()
    return result, name + "-" + digest[:12]
