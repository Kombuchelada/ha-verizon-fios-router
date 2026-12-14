# The Fios router's JSON API

The JSON API served by the Verizon Fios CHR30A's admin interface, as this integration uses it. The behavior below is as observed on a CHR30A running firmware 4.1.7.8822. Verizon can change any of it with a pushed firmware update.

The router only listens on 80/443: no SSH, Telnet or SNMP. Its HTTPS certificate is self-signed, for both `192.168.1.1` and `mynetworksettings.com`.

Send every call as a POST (a body-less one for plain reads), one at a time. GET works for most reads, but not all: `getNodeSpeedTestResult` answers 405 to it.

## Login flow

1. `POST /CRSP/open/getLoginToken` with an empty body. It returns `{"failedCount": N}`.
2. `POST /CRSP/open/login` with body `{"keepMeSignIn": false}` and header `Authorization: Basic base64("admin:<password>")`. A 200 sets an `authToken` cookie.
3. `GET /CreateXSRFToken`. Read the `x-xsrf-token` response header and send it on every later call. Without it, every call returns 403.
4. `POST /CRSP/logout` when done. Idle sessions expire after 600 s.

- A rejected login answers 401 `{"failedCount": N}`, and failures count toward a lockout (`getSystemSettings` shows `banTime: 10`). Never retry a failed login in a loop.
- A 403 or 419 means the XSRF token is stale: fetch a new one. A 401 means the session is gone.
- The router allows 10 concurrent sessions (`getSystemSettings` `sessionMax`).
- The `authToken` cookie is set for a bare IP address, which some HTTP clients' cookie jars refuse by default (aiohttp needs `CookieJar(unsafe=True)`).

### Telling it apart from the CR1000A

Setup checks the model before it sends the password, using only endpoints that need no login:

- The CHR30A answers `POST /CRSP/open/getLoginToken` with 200 `{"failedCount": N}`. A browser's GET gets 405.
- The CR1000A has no `/CRSP/` API and answers 404 there. It answers `GET /loginStatus.cgi` with JSON that has a `loginToken` key. That shape is from the [verizon_fios](https://github.com/skircr115/ha-verizonFiOS) integration's client, not observed here.

## Reads

| Purpose | Call |
|---|---|
| Model, firmware, serial, uptime (s), WAN state, public IPv4/IPv6 | `POST /CRSP/getRouterDetails` |
| Port status (link up, negotiated speed) | `POST /CRSP/getPortConfig`. `portType` 0 = WAN, 1 = 10G LAN, 2 = 2.5G LAN1, 3 = 2.5G LAN2 |
| Interface byte/packet counters (`broadband` = WAN) | `POST /CRSP/getNetworkConnections`. No endpoint reports a rate; take the difference between two reads, which carry a `timestamp` in ms |
| WAN and per-client bytes over the last hour, 12 h, day, week, month | `POST /CRSP/getBandwidthData` |
| Every client the router remembers | `POST /CRSP/getDeviceDetails`. `status` 1 = online. `blocked` is the per-device internet block. `connectionType`: 1 Ethernet, 5 2.4 GHz, 3/4/7 5 GHz, 8 6 GHz, 6/10–17 guest bands, 9 IoT |
| UPnP state | `POST /CRSP/getUpnpConfig` → `{"enabled":…,"autoCleanEnabled":…}` |
| Guest Wi-Fi state | `POST /CRSP/getWifiDetailsByNetworkType` `{"networkType":1}` (0 primary, 1 guest, 2 IoT). **The response includes the Wi-Fi passphrase in `key`.** The integration never copies it |
| Firmware upgrade running? | `POST /CRSP/getFirmwareUpgradeStatus` `{"kind":0}` → `{"status":0}`: 0 idle, 1 in progress, 2 failed, 3 invalid image. Nothing reports whether an update is *available*; `getUpdateCheckStatus` is 404 on the CHR30A |
| DHCP leases and reservations | `POST /CRSP/getVendorClassTable` `{"isConnList":true,"filterGuestDevices":false}`. Leases are in `connDHCPList`, reservations in `connStaticList`. Not used by the integration |
| Logs | `POST /CRSP/getLogs` `{"logType":"system","limit":100,"offset":0,"requestId":"<uuid>","startDateTime":"YYYY-MM-DDTHH:MM:SS","endDateTime":"…"}`. Not used by the integration |
| Per-port error/discard counters | `POST /CRSP/tr181/getParameterValues`, see below |

### Mesh extenders

This section comes from the admin page's own code (`static/js/main.*.js`, firmware 4.1.7.8822), which parses these responses with a schema, and from one user's router with three `CHR30A-E` extenders on Ethernet backhaul (firmware 4.1.7.8826, hardware 0.0.4). There, `bitRate` 2.5 read 2.5 Gbps on System Info, and an extender that lost power dropped out of `extenderInfoList` rather than turning `None`, and was listed again on its own once power came back. Wi-Fi and coax backhaul and `ledStatus` values other than normal haven't been seen yet.

`getRouterDetails` carries `extenderInfoList`, one entry per paired extender, and leaves it out when there are none. The admin page's System Info shows these entries. Each has:

- `deviceName`, `modelName` (`CHR30A-E` for a CHR30A in the extender role; the code also knows `CE1000A`, `CME1000` and `E3200`), `softwareVersion`, `hardwareVersion`, `serialNumber`, `upstreamInterfaceMACaddress`, `upTime` (s), `ipv4Address`, `ipv6Address`, `subnetMask`, `defaultGateway`, `wifiChipsetVersions` (per band; absent on the E3200).
- `backhaulType`: `Ethernet`, `Wi-Fi`, `Coax` or `None`. The page shows `None` as "Disconnected".
- For `Ethernet` and `Coax`, `bitRate`. For `Wi-Fi`, `phyRate`, `wifiAlias` (`WLAN_24G`, `WLAN_5G`, `WLAN_5G_2`, `WLAN_6G`), `wifiStandard` (`a` … `be`), `wifiChannel`, `wifiChannelWidth` (`20MHz` … `320MHz`) and `wifiSecurity` (0 none, 1–2 WPA2, 3 WPA3, 4 WPA2/WPA3). The page shows both rates followed by "Gbps", so they're in Gbit/s.
- `ledStatus`, the extender's light: `Solid White`/`Dim White` normal, `Off`/`Led Off`, `Fast Blink Red` overheating, `Hard Blink Red` failure, `Solid Yellow` no internet, `Fast Blink White` updating or restarting, `Hard Blink Blue`/`Fast Blink Blue`/`Fast Blink Red 1s` WPS pairing, in progress/succeeded/failed, `Solid Green` Wi-Fi off, `Fast Blink Yellow` poor Wi-Fi coverage, `Hard Blink Yellow` poor backhaul signal, `Hard Blink Green` backend support. The integration names each state by its meaning, not its color.

`getDeviceDetails` lists extenders too, with `isExtender: true`. Clients carry `parentMac`, `parentType` and `connectedVia`, the node they're attached to; the page shows `connectedVia` as "Connected to". Other extender reads in the page's code, not used by the integration: `getExtenderStatus` (the same entry, asked of an extender's own admin page), `getExtenderPairStatus` → `{"isPaired":…}`, `getBackhaulLogs`.

### TR-181

`POST /CRSP/tr181/getParameterValues` `{"parameters":["Device.…", …],"reportFormat":"NameValuePair"}` → `{"report":{"<path>":value}}`.

- One unreadable path fails the whole request with 400 "Set TR181 Info Error", so probe one path at a time.
- `*` wildcards fail. A trailing `.` returns a subtree.
- Readable: `Device.Ethernet.Interface.{1..6}.` (status, `CurrentBitRate`) and `Device.Ethernet.Interface.N.Stats.` (bytes, packets, errors, discards). Interfaces 1–4 are 10G LAN, 2.5G LAN1, 2.5G LAN2 and WAN; 5 is the unused SFP WAN cage, 6 the CPU port. The router's own descriptions are off by one from these labels (interface 2 calls itself `2.5G_LAN2`), but the speeds line up with `getPortConfig`'s `portType`.
- Not readable: `Device.DeviceInfo.` and its children (memory, CPU, temperature, firmware images), `Device.WiFi.Radio.N.Stats.`, `Device.Ethernet.Link.N.`.
- The integration reads errors and discards for interfaces 1–4 in one call (16 parameters). If that call fails, only the error and discard sensors go unknown.

## Writes the integration makes

Nothing else is ever written.

| Action | Call |
|---|---|
| UPnP on/off | `POST /CRSP/updateUpnpConfig` `{"enabled":…,"autoCleanEnabled":…}`. Off stops the whole UPnP daemon (SSDP and the IGD), so Home Assistant's own UPnP/IGD integration can't work while it's off |
| Guest Wi-Fi on/off | `POST /CRSP/updateWifiDetailsByNetworkType` `{"networkType":1,"wifiInfoList":[{"radioAlias":"WLAN_24G","enabled":true}]}`. A partial update, one entry per band. With SON on (`sonEnabled`, one SSID steered across bands) send only the `sonRadioAlias` band. The radios take 10–15 s to settle |
| Block/allow one device's internet | `POST /CRSP/updateDeviceDetails/<MAC>` `{"blocked":true}` or `false`. The same block as the admin page's Devices → Block switch, not a parental-control rule |
| Reboot | `POST /CRSP/updateRouterDetails` `{"action":0}` |
| Speed test to one mesh extender | `POST /CRSP/startNodeSpeedTest` `{"ipAddress":"<extender ipv4Address>"}`, only when `getSpeedTestMode` is 1 or 2. The integration asks once, when the router first lists extenders, and makes the speed test entities only if so. Then `POST /CRSP/getNodeSpeedTestResult` every 5 s until download, upload and latency are all in, a 500, or 180 s. From the admin page's code; not yet run against extenders, because the one router with extenders seen so far answers 0 |

## Dangerous endpoints

- **`updateRouterDetails` is also the factory reset.** `action` 1 restores defaults; `action` 2 restores them keeping the admin password. The integration's client refuses any body on that path other than `{"action":0}`, and a test pins it.
- Firmware upload/upgrade, backup/restore, Wi-Fi radio and password settings, port forwarding, DNS and DHCP changes are also in the API. The integration calls none of them.

## Things that look useful and aren't

- **Speed test.** `startNodeSpeedTest {"ipAddress":…}` tests the link to a mesh extender, not the WAN. `getSpeedTestMode` → `{"speedTestMode":N}`: 0 not supported (what a router without extenders answers, and also firmware 4.1.7.8826 with three extenders, whose admin page then shows no speed test), 1 extenders only, 2 full. The page polls `getNodeSpeedTestResult`: 200 while running, with `downloadMbps`, `uploadMbps` and `latencyMs` filled in as each stage finishes; 405 when no test has started; 500 with `errorMsg` on failure. So the 405 seen there may mean "no test", not "wrong method". The result's `ipAddress` names the extender under test. `getNodeSpeedTestHistory` → `{"historyList":[{"isExtender":0|1,"downloadMbps":…,"uploadMbps":…,"latencyMs":…,"date":…}]}` names no extender, so a past result can't be tied to one of several. The integration runs a test only when its button is pressed (see [Writes](#writes-the-integration-makes)).
- `getWifiStatus` and `getUpdateCheckStatus` are 404 on the CHR30A.
