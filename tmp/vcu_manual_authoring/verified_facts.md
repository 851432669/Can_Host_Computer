# Local CAN Upgrade Tool verified facts

Verified against the current source tree on 2026-08-13. This file is the factual boundary for the bilingual user manual.

## Scope and product identity

- Product: `STM32 CAN升级工具` / STM32 CAN Upgrade Tool, Local offline edition.
- Main window title: `STM32 CAN升级工具 - <username>`.
- Pages: CAN connection, firmware flashing, and user center.
- Account authorization is file based and fully offline. No cloud service is required.
- Client requests use `*.canreq.json`; signed authorization files use `*.canauth.json`.

## Roles and account operations

- Roles are `USER` and `ADMIN` only. Normal users cannot see or execute App switching.
- Account name is required, at most 64 characters, and unique without case distinction.
- Registration requires account, display name, password, and password confirmation.
- Password reset requires account, new password, and confirmation.
- License extension requires an existing account. If still valid, extension starts from the old expiry; otherwise it starts at signing time.
- Authorization login is a one-time signed login request and is only valid while the account authorization remains valid.
- Signed files are bound to the originating request, request digest, machine ID, account, and relevant password derivation.
- Each authorization file can be consumed once. Import must happen on the computer that created the request and has the pending local request.
- Passwords are stored as PBKDF2-HMAC-SHA256 derivations (310,000 iterations, random 16-byte salt), never as plaintext.
- Machine IDs are non-secret fingerprints beginning with `PC-`; the underlying Windows MachineGuid is not included in requests.
- The client contains only the Ed25519 public verification key. The private signing key stays under administrator control.

## Client storage

- Local authentication database: `%LOCALAPPDATA%\STM32CANUpgrade\data\local_auth.db`.
- Upgrade audit database: `%LOCALAPPDATA%\STM32CANUpgrade\data\upgrade_history.db`.
- GUI settings: `%LOCALAPPDATA%\STM32CANUpgrade\data\gui_settings.ini`.
- Rotating application log: `%LOCALAPPDATA%\STM32CANUpgrade\logs\app.log` (2 MB per file, three backups).
- Settings remember the last interface, channel, bitrate, and firmware path; key contents are not persisted by that mechanism.

## Administrator signing tool

- Window title: `CAN上位机本地授权签发工具`.
- Inputs: Ed25519 private key path, optional private-key password, request file, authorization days (1–3650), and account role for registration.
- Supported actions: `REGISTER`, `RESET_PASSWORD`, `LOGIN`, and `EXTEND_LICENSE`.
- Before signing, the tool shows a preview and asks the operator to confirm action, account, and machine ID.
- Registration controls role and validity period. Extension preserves role. Reset and one-time login preserve the original role and authorization period.
- Default signing key path is `keys/admin_private_key.pem` relative to the administrator tool.
- Issuance ledger: `LocalAuthAdmin\data\issued_authorizations.db` (or the packaged executable's adjacent `data` directory).
- Registration uniqueness is enforced case-insensitively within the shared signing database. A single controlled signing station/shared database is required for organization-wide uniqueness.
- The current GUI records issuance data but has no built-in history viewer. The database is for controlled backup/audit and must not be edited manually.

## CAN connection

- Supported interface choices: PEAK PCAN; USBCAN-I; USBCAN-II; USBCAN-E-U; USBCAN-2E-U; USBCAN-4E-U.
- PCAN channels: USB1 through USB16. ZLG channel choices depend on hardware (CAN1, CAN1/2, or CAN1–4).
- GUI bitrate choices: 100, 125, 250, 500, 800, and 1000 kbps.
- The current Bootloader/App build uses 125 kbps. GUI, Bootloader, and App must use exactly the same bitrate.
- `连接并读取状态` opens the adapter/channel and probes Bootloader then App. Opening the channel is distinct from receiving a target response.
- CAN identifiers: PC to Boot command 0x600, PC to Boot data 0x601, Boot response 0x580, PC to App command 0x602, App response 0x581.

## Firmware input and security

- Accepted firmware extensions: `.bin`, `.hex`, `.ihx`.
- App A base: `0x08008000`; App B base: `0x08013000`; maximum image size: 45,056 bytes; minimum: 8 bytes.
- BIN images are identified by their vector table. Intel HEX records are checksum checked, must contain EOF, must stay inside exactly one slot, and must include the first eight vector-table bytes at the slot base.
- The selected A/B build must match the inactive target slot reported by Bootloader.
- Key input is exactly 48 bytes: first 16 bytes AES-128 key, next 32 bytes HMAC-SHA256 key. A binary 48-byte file or 96 hexadecimal ASCII characters is accepted.
- The upgrade payload uses AES-128 CTR confidentiality plus HMAC-SHA256 authentication and CRC32 integrity checking.
- The deterministic per-image nonce allows the same firmware and key to resume an interrupted transfer.

## Flashing and A/B behavior

- Flash page fields: firmware file, AES/HMAC key, flash and run App, run App, App reset to Boot, and administrator-only App switch.
- Flash flow: obtain Boot state, enter upgrade, receive inactive target slot, send security metadata, negotiate resume, transfer sequenced data packets, finalize, validate, then run the new App.
- Each CAN data packet carries at most four firmware bytes and requires acknowledgement.
- Boot recovery window is 500 ms when there is no upgrade request and a valid App exists.
- After an upgrade request, 35 seconds without actual upgrade frames causes Boot to clear the request and return to a valid active App. Status polling does not extend this timer.
- New updates erase/write only the inactive slot. The active App remains the fallback until final HMAC, CRC, vector, and flash checks pass.
- An interruption can resume only with the same firmware and key; some packets after the last stored breakpoint may be retransmitted.
- App switching is administrator-only, requires the other slot to be valid/authenticated, and abandons an unfinished breakpoint after confirmation.

## Status codes and history

- Device statuses: 0x00 success; 0x01 unknown command; 0x02 state not allowed; 0x03 firmware/data length; 0x04 flash erase/write; 0x05 sequence; 0x06 CRC32; 0x07 target/vector validation; 0x08 HMAC authentication; 0x09 security metadata.
- History records adapter/channel/bitrate, target identity and versions, firmware filename/format/size/SHA-256/CRC32/version, key fingerprint, operator, result, failure context, and duration.
- Failed/interrupted duration is stored as -1; successful duration is stored to millisecond precision.
- On startup, unfinished RUNNING records are recovered as INTERRUPTED and open CAN sessions are closed logically.
- History search supports date ranges, quick ranges, partial hardware-ID search, pagination, and detail inspection.

## Forbidden legacy assumptions

- Do not reuse the old manual's VCU generation workflow, old license-file names, old firmware format list, or old default bitrate.
- Do not claim cloud operation, online registration, private-key distribution, in-client signing, or an administrator issuance-history screen.
