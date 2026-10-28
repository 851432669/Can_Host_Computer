"""原生试点白名单；仅编译关键模块，不改变模块 API、固件密钥值或 CAN 协议。"""
COMMON = ("app.security.operation_policy", "app.security.firmware_keys",
          "app.security.authorization_time")
PROFILES = {
    "local": COMMON + ("app.auth.signed_account", "app.auth.operation_auth", "app.auth.account_grant",
                        "app.auth.legacy_grant"),
    "cloud": COMMON + ("app.cloud_auth.state_validation", "app.cloud_auth.operation_auth",
                        "app.cloud_auth.crypto", "app.cloud_auth.machine_key_storage",
                        "app.cloud_auth.account_license"),
    "viewer": (),
}
TOOL_VERSIONS = {"nuitka": "4.3.1", "ziglang": "0.15.2"}
