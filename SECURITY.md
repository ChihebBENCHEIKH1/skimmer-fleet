# Security

Every change is checked before it can be merged. The checks also run every Monday, because new holes are found in old code.

| Check | What it looks at | Tool |
|---|---|---|
| Code | Kotlin, C, JavaScript, Python and the pipeline itself | CodeQL |
| Known holes in libraries | The exact version of all 142 libraries of the server and the 50 of the engineering model | OSV-Scanner |
| Leaked passwords | Every commit ever made, because deleting a password does not take it back | Gitleaks |
| Random input | `order_read()`, the only code on the device that reads what somebody else sent | libFuzzer |
| Attack | The running server, attacked as the logged-in operator | ZAP |

The pipeline is [security.yml](.github/workflows/security.yml). To run parts of it on your own computer:

```bash
make -C firmware fuzz     # needs clang
make -C simulator fleet && (cd backend && ./gradlew bootJar) && python3 security/attack.py     # needs Docker
```

## Does the attack find anything?

A scan that finds nothing can mean two things: there is no hole, or the scan was no good. So it was run three times:

| Server | ZAP says | The check says |
|---|---|---|
| As it is | Nothing found | **Pass.** 2,422 requests got in, and no message was lost |
| With two holes planted on purpose | Both found: a script in a page, and a way to read any file | **Fail** |
| As it is, but the attack has a wrong password | Nothing found | **Fail.** The attack got into no call at all |

The third line is why [attack.py](security/attack.py) does not trust ZAP alone. It asks the server's own counters how often each call was reached, and it fails when a call is missing. A test compares the list of calls with the server, so a new call cannot be forgotten.

The random input was tried the same way: a text buffer that is too short and a missing limit were both found within 30 seconds.

## What was found and fixed

- **Guessing the password had no limit.** 200 wrong passwords took 1.1 seconds. Now an address waits one minute after 5 wrong ones. Guesses sent at the same moment do not get around it: at most 8 are checked.
- **`/api/alerts?=` counted as a failure of the server** and put a long error into the log, so a visitor could fill the log. Now it is a normal "bad request".
- **The page had no rule for two things** it never does: sending forms, and changing where its links start. Both are now forbidden.

The first one was found by hand. ZAP did not report it.

## Looked at and accepted

| Found | Why it stays |
|---|---|
| Password sent without HTTPS | The server only talks to its own computer. HTTPS must come before it goes online |
| No token against forged requests (CSRF) | The login is a header that a browser never adds by itself |
| `/actuator/health` is open | On purpose. It only says "UP" |
| Pillow 13.0.0, a library of the engineering model, can crash on a crafted picture ([GHSA-rr9w-vmjp-9cg9](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9)) | No fixed version exists yet. Nothing here uses that part of Pillow or opens pictures from strangers. The exception ends on 1 February 2027, and then the check fails again |

## Known limits

- **The limit counts addresses.** Someone with many of them gets more guesses, so the password must be long and random.
- **Behind a proxy** all visitors would look like one address. The server must then read the real one.
- **No limit on open pages.** `/api/live` stays open for each visitor. It takes no input, so the attack leaves it out.
- **The devices have no login yet.** It comes with MQTT.
- **The versions of ZAP, OSV-Scanner and Gitleaks** are changed by hand. Everything else gets a pull request when there is a newer one.

## Why every tool has a long number

The pipeline names each tool by the fingerprint of its content, not by its version. A version is a label, and a label can be moved to other code. In March 2026 this [happened to Trivy](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23), a security scanner, which then stole passwords from the projects that used it.

## Report a problem

Please use **Report a vulnerability** on the [Security page](https://github.com/ChihebBENCHEIKH1/skimmer-fleet/security), so that it stays private until it is fixed.
