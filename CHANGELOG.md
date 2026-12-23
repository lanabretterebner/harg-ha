# Changelog

## Unreleased (documentation and examples only)

- New example card for the Betriebsüberwachung: [monitor.yaml](examples/monitor.yaml), for a Manual card with `custom:button-card` installed. It shows the state and every notice; "Gelesen" hides a notice for the signed-in user on this browser. Frontend unchanged.
- Install instructions for HA 2026.11, where the built-in Marketplace replaces HACS: add the repository under Settings → Marketplace → Add from link (type Dashboard); the card is served as `/local/community/harg-ha/hargassner-thermostat-popup.js` (HACS served the same file there; the Marketplace keeps the old `/hacsfiles/…` path for compatibility only), and the global loader example uses that path. The Energy instructions name the new Gas tab of the energy settings. Frontend and app unchanged; checked against a real HA Core 2026.11.2 (frontend 20261028.6).

## 1.4.17

- The dashboard card no longer re-renders on every state change in the house: Home Assistant hands every card a new state object whenever any entity changes, and both thermostat cards redid their whole update each time (on a phone, with two cards, several times a second). A card now updates only when its own climate entity, its room-correction number, the connection, the user, the configuration, the language or the entity registry changed. Gestures and commands still check the live state every time; a pending request always renders. Popup, dial and command behaviour unchanged.
- The room-correction dial confirms a request from Home Assistant's own timestamps only (a readback of the requested value newer than the state seen at the request). Before, Home Assistant's time was compared with the phone's clock, so a phone a few seconds ahead of or behind Home Assistant left every request on "Bestätigung unklar" and never offered "±0" again. An older echo still confirms nothing.
- Include the independently versioned app 1.6.12 (see `hargassner-dashboard/CHANGELOG.md`). Update the app separately through Supervisor.

## 1.4.16

- Works with HA 2026.11: the dial follows the confirmed value after a dropped tap. HA 2026.11 (frontend 20261028) copies a new state into its native target dial only while no tap is waiting to be sent. When the card or popup drops a +/− tap unsent (target, phase or basis changed inside the 250 ms send window, connection or session lost, the popup closed, a refused request, or + and − back on the confirmed value), the dial stayed on that never-sent number and ignored every later update until the popup was reopened. The shared control lease now releases that native hold and shows the displayed value again. No new service call; correction-only and target contracts unchanged; earlier HA frontends are unaffected. Tests run HA 20261028.6's own native dial code (Apache-2.0) against card and popup for both circuits.
- Keep the independently versioned app 1.6.11 unchanged.

## 1.4.15

- Add "Korrektur ±0" to the card and the popup (owner, 2026-11-18). It is offered only for a confirmed non-zero room correction with nothing collected or requested, in °C. With a qualified target it requests the configured base (target minus the current correction) through the same shared intent and guarded `climate.set_temperature` path as a native gesture, so the native control stays inert until the coherent readback; with an unknown target the correction dial shows a "±0" step that sends 0 through its existing `number.set_value` path. A transport error leaves the request shown as unconfirmed, never as done; a definitive rejection shows the confirmed value again.
- Group the five energy totals the adapter now always publishes (backend `energy_totals_v1`): Pelletverbrauch (Förderzähler) and Pelletenergie (Schätzung) under Pelletslager, Brennerstunden and Brennerstarts under Kessel, Heizgradtage under Steuerung. Matched by immutable MQTT identity like every other entity; without the backend update nothing changes. Device-page grouping version 1.5.0 replaces an older grouping already running in the page.
- Include the independently versioned app 1.6.5, which also contains the unpublished 1.6.4: room checks report only lasting heating problems, the optional Benachrichtigungsdienst check (`notify_watch`, off by default) and the Betriebsüberwachung restart/clock fixes (see `hargassner-dashboard/CHANGELOG.md`). Update the app separately through Supervisor.

## 1.4.14

- Include the independently versioned app 1.5.5. Its optional monitor now ignores a check kind it does not know instead of reporting all three components invalid and notifying for each; both known checks are still required and no current report changes its verdict. Update the app separately through Supervisor.
- Document three limits that this release does not change: the monitor cannot see a controller that has left the broker (none of its three components observes the MQTT session); `1x Heizen` and `1x Absenken` end silently when the controller itself returns the circuit to Auto, and no end time is displayed because the controller clock has no NTP client; and the one-time charge trigger's `0` report is the trigger resetting itself, not a completed charge and not a rejection. Also note that the controller's 60 s / 3600 s telemetry cadence is a default a cloud command can change.
- Change nothing in the thermostat frontend except its version number; card and popup behavior are those of 1.4.12.

## 1.4.13

- Installed by the owner on 2026-11-16.

- Include the independently versioned app 1.5.4. Its optional monitor accepts a relay clock up to 5 s ahead of the HA host, recovers from a backward step of the HA host's clock at the next poll instead of staying at `clock_invalid` until the old time has passed, and keeps real alerts under their own reason meanwhile. Update the app separately through Supervisor.
- Change nothing in the thermostat frontend except its version number; card and popup behavior are those of 1.4.12.

## 1.4.12

- Keep a correction-dial drag that crossed the whole open bottom gap at the end it left through: back on the ring beyond the gap the dial no longer jumps to the opposite end, and follows the pointer again once the pointer is nearer to the held value along the ring than across the gap. A new press on the ring still selects its own value.
- Keep all independently versioned app 1.5.3 files unchanged.

## 1.4.11

- Keep a correction-dial drag that passes −3 or +3 at that end across the whole open bottom gap instead of flipping to the opposite end past straight-down; only a new press in the gap selects the nearer end.
- Select nothing while the dial has a zero-size or non-finite measured rectangle.
- Discard an unsent drag draft when its release cannot be sent or another surface's request for the same correction is pending; step minus/plus from the confirmed or requested value or an already queued step, never from a drag draft.
- Restore the release numbers of the 1.4.8 and 1.4.9 layout paragraphs in the README. Keep all independently versioned app 1.5.3 files unchanged.

## 1.4.10

- Snap correction-dial touches in the open bottom gap to the nearer end, so a touch just past −3 no longer selects +3; ignore touches on the centre value text.
- Display and send a zero correction as 0, never −0.
- Release the card's six-mode selector when its own mode request settles, even if the climate became unavailable meanwhile.
- Update the Settings-first global loader and tile examples to this version. Include the independently versioned app 1.5.3.

## 1.4.9

- Show the actual room temperature as Ist directly below the set/correction number, including narrow native dials. Keep zero readings and explicitly show unavailable readings without inventing a value.
- Keep all thermostat cards at a fixed 400px height across missing sensors, native/fallback targets, status text, pending/rejected commands, reconnects and helper failures.
- Retain separate rounded minus/plus buttons, centered vertical mode/status rows, native controls and guarded correction-only writes.
- Preserve popup behavior and all 15 independently versioned app 1.5.2 files unchanged.

## 1.4.8

- Collapse the unavailable native target region only while the independent room-correction fallback is shown; restore native spacing when the configured target is available.
- Show popup correction controls before Modus and status; stack card Modus and status vertically with centered spacing.
- Keep native controls mounted, preserve command/readback behavior and retain separately rounded minus/plus buttons.
- Keep the independently versioned ingress/monitor app 1.5.2 byte-identical.

## 1.4.7

- Give minus and plus separate rounded, filled, subtly bordered buttons with a visible gap and 44-pixel touch targets.
- Preserve compact card spacing, correction bounds, six-mode selection and existing command/readback behavior.
- Include the independently versioned optional ingress/monitor app 1.5.2 with notification-outbox, bounded configuration and incomplete-response fixes; update it separately through Supervisor.

## 1.4.6

- Compact thermostat cards with aligned mode/status rows and Mushroom-style filled adjustment controls.
- Remove visible step/range captions and redundant explanatory text; preserve enforced limits and accessible labels.
- Preserve target/correction authority, unknown-value presentation, six-mode selection and native control behavior.
- Keep the separately versioned ingress/monitor app 1.5.1 unchanged.

## 1.4.5

- Keep a separately qualified room-correction control available in the card and popup when Auto has no qualified configured target basis.
- Preserve unknown configured targets, missing room readings, independent mode availability and backend command qualification.
- Keep the separately versioned Supervisor ingress/monitor app 1.5.1 unchanged.

## App 1.5.1 checkpoint (frontend 1.4.4 unchanged)

Preserve the Supervisor environment through S6's with-contenv wrapper so enabled
health monitoring starts alongside ingress. Startup errors log only fixed stage
names. Six startup regressions and an exact digest-pinned image/init comparison
cover the missing-environment failure and correction. Thermostat frontend bytes,
monitor transport, TLS, permissions and durable state contracts are unchanged.
Existing frontend tags and release assets are preserved.


## 1.4.4

- Retire popup temperature API and debounce leases synchronously for coalesced connection/user and connectivity changes before Lit renders.
- Subscribe only to owned native connection/config contexts; preserve existing hass setters and clean up on stop/reparent. Keep native nodes mounted and repeated-session drafts intact.
- Add portable lifecycle regressions and eight real-DOM/context checks; extend maintained bounded installed-native probes.
- Keep the separately versioned Supervisor ingress/monitor app 1.5.0 byte-identical.

## 1.4.3

- Preserve connection/user-scoped temperature API and debounce leases across reconnect and ABA, retaining uncertain requests without false rejection.
- Keep submitted target stable and inert until qualified reconciliation; serialize burst adjustments and preserve independent six-mode controls.
- Ship maintained bounded installed-native probes and automated local-only browser fixtures.
- Include separately versioned Supervisor app 1.5.0 with optional disabled-by-default independent health monitoring, durable notification outbox and authenticated read-only status.

## 1.4.2

- Keep existing native card/control nodes during target changes; rotate only guarded callback/API leases.
- Capture desired targets before debounce and retain them through pending or uncertain readback, with explicit status. Revert only on a bound rejection; never retry automatically.
- Share memory-only ordered intent between card/popup surfaces; reconcile genuine mode/base changes and keep independent mode controls usable.
- Preserve last confirmed inert targets for other-circuit/source gaps without an eight-second unmount. The ingress app remains 1.4.0 unchanged.

## 1.4.1

- Keep the last confirmed target visibly inert during qualified mode, base, offset and phase readback, with a fixed eight-second limit.
- Cover both the custom thermostat card and native more-info popup; keep current reported mode/status truthful.
- Permanently retire callbacks from earlier target contexts, including fully-qualified updates without a missing-target stage.
- Leave the optional Supervisor ingress app at 1.4.0 with identical source and configuration.

## 1.4.0

- Preserve the last confirmed thermostat dial during a bounded, qualified room-offset readback. Block stale and already-debounced service calls while it reconciles.
- Admit all authenticated HA users to the ingress panel.
- Support a fixed LAN TCP address with original TLS hostname verification; add bounded read reconnect and credential-free diagnostics.

## 1.3.0

Add a discoverable Hargassner Thermostat dashboard card with native visual
configuration, target dial, separate measured room/correction, the same six-mode
menu/icons and status. Add logical headings inside the existing device page
while retaining native rows/actions and one unchanged MQTT device. Include a
full grouped dashboard example and dedicated UI installation instructions.

## 1.2.0

Add offline native mode icons and a read-only Heizkreisstatus line to the
single Modus popup. Include the existing dashboard Ingress proxy as a Supervisor
app repository, status-aware native tiles, entity-naming reference and separate
installation instructions. Native preset forwarding and temperature behavior
remain unchanged. The intermediate 1.1.1 icon draft was not published.

## 1.1.0

Replace both native thermostat mode selectors with one Modus menu containing
the six Hargassner choices. Only an explicit selection invokes the existing
preset action. Package the module as a HACS Dashboard custom repository and
provide optional native tiles without inline preset selectors.

## 1.0.0

Earlier manual resource hid the duplicate HVAC menu while retaining the native
preset menu. It is superseded by the single Modus menu.
