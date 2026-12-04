"""Opt-in Linux PAM integration test, using only disposable accounts and tokens.

Set TINYTOUCH_PAM_MODULE to a built pam_pkcs11.so. SoftHSM must be installed,
or set TINYTOUCH_SOFTHSM_MODULE and SOFTHSM2_UTIL to unpacked package paths.
No real passwords, authentication files, services, or hardware are used.
"""

import ctypes as c
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORD = "fixture-correct-password"
PIN = "111111"


def run(*args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kwargs)


class Message(c.Structure):
    _fields_ = [("style", c.c_int), ("text", c.c_char_p)]


class Response(c.Structure):
    _fields_ = [("text", c.c_void_p), ("code", c.c_int)]


Callback = c.CFUNCTYPE(
    c.c_int,
    c.c_int,
    c.POINTER(c.POINTER(Message)),
    c.POINTER(c.POINTER(Response)),
    c.c_void_p,
)


class Conversation(c.Structure):
    _fields_ = [("callback", Callback), ("data", c.c_void_p)]


def authenticate(directory, service, pin, password):
    libc = c.CDLL("libc.so.6")
    libc.calloc.argtypes = [c.c_size_t, c.c_size_t]
    libc.calloc.restype = c.c_void_p
    libc.strdup.argtypes = [c.c_char_p]
    libc.strdup.restype = c.c_void_p
    pam = c.CDLL("libpam.so.0")
    pam.pam_start_confdir.argtypes = [
        c.c_char_p,
        c.c_char_p,
        c.POINTER(Conversation),
        c.c_char_p,
        c.POINTER(c.c_void_p),
    ]
    pam.pam_authenticate.argtypes = [c.c_void_p, c.c_int]
    pam.pam_end.argtypes = [c.c_void_p, c.c_int]
    prompts = []

    @Callback
    def converse(count, messages, responses, data):
        rows = c.cast(libc.calloc(count, c.sizeof(Response)), c.POINTER(Response))
        for i in range(count):
            message = messages[i].contents
            if message.style == 1:
                kind = "pin" if message.text.decode().endswith(" PIN: ") else "password"
                prompts.append(kind)
                rows[i].text = libc.strdup(
                    (pin if kind == "pin" else password).encode()
                )
            elif message.style not in (3, 4):
                return 19  # PAM_CONV_ERR
        responses[0] = rows
        return 0

    handle = c.c_void_p()
    conversation = Conversation(converse, None)
    status = pam.pam_start_confdir(
        service.encode(),
        b"tinytouch-fixture",
        c.byref(conversation),
        os.fsencode(directory),
        c.byref(handle),
    )
    assert status == 0, f"pam_start_confdir failed: {status}"
    try:
        status = pam.pam_authenticate(handle, 0)
        return status, prompts
    finally:
        pam.pam_end(handle, status)


def isolated_test(module, soft_module, soft_util):
    # Refuse to mount over real account files outside a single-user namespace.
    mapping = Path("/proc/self/uid_map").read_text().split()
    if not (
        len(mapping) == 3
        and mapping[0] == "0"
        and mapping[1] != "0"
        and mapping[2] == "1"
    ):
        raise RuntimeError("This test requires an unprivileged single-user namespace")
    with tempfile.TemporaryDirectory(prefix="tinytouch-pam-") as temporary:
        directory = Path(temporary)
        account_hash = run(
            "openssl", "passwd", "-6", "-stdin", input=PASSWORD + "\n"
        ).stdout.strip()
        accounts = {
            "passwd": "tinytouch-fixture:x:0:0:PAM fixture:/tmp:/bin/sh\n",
            "group": "root:x:0:\n",
            "shadow": f"tinytouch-fixture:{account_hash}:20000:0:99999:7:::\n",
        }
        for name, contents in accounts.items():
            source = directory / name
            source.write_text(contents)
            run("mount", "--bind", str(source), f"/etc/{name}")

        for name in ("present", "absent"):
            tokens = directory / name
            tokens.mkdir()
            (directory / f"{name}.conf").write_text(
                f"directories.tokendir = {tokens}\nobjectstore.backend = file\nlog.level = ERROR\n"
            )
        os.environ["SOFTHSM2_CONF"] = str(directory / "present.conf")
        token_args = [soft_util, "--module", soft_module]
        run(
            *token_args,
            "--init-token",
            "--free",
            "--label",
            "TinyTouch-test",
            "--so-pin",
            "999999",
            "--pin",
            PIN,
        )

        key = directory / "key.pem"
        cert = directory / "cert.pem"
        run(
            "openssl",
            "req",
            "-new",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-subj",
            "/CN=TinyTouch-test",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        )
        import_args = [
            *token_args,
            "--token",
            "TinyTouch-test",
            "--pin",
            PIN,
            "--id",
            "01",
            "--label",
            "fixture",
        ]
        run(*import_args, "--import", str(key))
        run(*import_args, "--import", str(cert), "--import-type", "cert")
        digest = (
            run(
                "openssl", "x509", "-in", str(cert), "-noout", "-fingerprint", "-sha256"
            )
            .stdout.strip()
            .split("=", 1)[1]
        )
        mapping_file = directory / "digest_mapping"
        mapping_file.write_text(f"{digest} -> tinytouch-fixture\n")
        config = (ROOT / "hosts/meshify/omarchy/tinytouch/pam_pkcs11.conf").read_text()
        config = config.replace("/usr/lib/opensc-pkcs11.so", soft_module).replace(
            "file:///etc/tinytouch/digest_mapping", f"file://{mapping_file}"
        )
        (directory / "pkcs11.conf").write_text(config)
        (directory / "password-only").write_text("auth required pam_unix.so nodelay\n")
        (directory / "fallback").write_text(
            f"auth sufficient {module} config_file={directory}/pkcs11.conf\n"
            "auth required pam_unix.so try_first_pass nodelay\n"
        )

        def check(label, service, pin, password, success, prompts):
            status, actual_prompts = authenticate(directory, service, pin, password)
            outcome = "ALLOW" if status == 0 else "DENY"
            print(f"{label} | {outcome} | prompts: {actual_prompts}", flush=True)
            assert (status == 0) == success, label
            assert actual_prompts == prompts, label

        check("password control", "password-only", "", PASSWORD, True, ["password"])
        check(
            "wrong password control", "password-only", "", "wrong", False, ["password"]
        )
        check("empty PIN fallback", "fallback", "", PASSWORD, True, ["pin", "password"])
        check(
            "wrong PIN fallback",
            "fallback",
            "123456",
            PASSWORD,
            True,
            ["pin", "password"],
        )
        check(
            "wrong PIN and password",
            "fallback",
            "123456",
            "wrong",
            False,
            ["pin", "password"],
        )
        check("valid smart-card proof", "fallback", PIN, "wrong", True, ["pin"])

        # Keep the mapped certificate but replace its private key. A correct PIN
        # must not authenticate when the challenge signature cannot verify.
        run(
            "pkcs11-tool",
            "--module",
            soft_module,
            "--token-label",
            "TinyTouch-test",
            "--login",
            "--pin",
            PIN,
            "--delete-object",
            "--type",
            "privkey",
            "--id",
            "01",
        )
        run(
            "openssl",
            "genpkey",
            "-algorithm",
            "RSA",
            "-pkeyopt",
            "rsa_keygen_bits:2048",
            "-out",
            str(key),
        )
        run(*import_args, "--import", str(key), "--no-public-key")
        check(
            "bad signature fallback",
            "fallback",
            PIN,
            PASSWORD,
            True,
            ["pin", "password"],
        )
        check(
            "bad signature and password",
            "fallback",
            PIN,
            "wrong",
            False,
            ["pin", "password"],
        )
        os.environ["SOFTHSM2_CONF"] = str(directory / "absent.conf")
        check("absent reader fallback", "fallback", "", PASSWORD, True, ["password"])
        check(
            "absent reader wrong password", "fallback", "", "wrong", False, ["password"]
        )


class TinyTouchPAMTest(unittest.TestCase):
    @unittest.skipUnless(
        sys.platform == "linux" and os.environ.get("TINYTOUCH_PAM_MODULE"),
        "opt-in: set TINYTOUCH_PAM_MODULE to test a built module on Linux",
    )
    def test_password_fallback_and_smart_card_proof(self):
        subprocess.run(
            [
                "unshare",
                "--user",
                "--map-root-user",
                "--mount",
                "--fork",
                sys.executable,
                str(Path(__file__).resolve()),
                "--isolated",
                str(Path(os.environ["TINYTOUCH_PAM_MODULE"]).resolve()),
                os.environ.get(
                    "TINYTOUCH_SOFTHSM_MODULE", "/usr/lib/softhsm/libsofthsm2.so"
                ),
                os.environ.get("SOFTHSM2_UTIL")
                or shutil.which("softhsm2-util")
                or "softhsm2-util",
            ],
            check=True,
        )


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--isolated":
        isolated_test(*sys.argv[2:])
    else:
        unittest.main()
