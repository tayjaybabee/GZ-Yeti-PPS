from __future__ import annotations

import time
import traceback
from dataclasses import dataclass
from typing import Optional, Any

import PySimpleGUI as sg
from box import Box

from gz_yeti_pps.log_engine import ROOT_LOGGER, Loggable
# from your_module import YetiController  # <-- replace with your actual import

MOD_LOGGER = ROOT_LOGGER.get_child('controller_ui')


@dataclass
class UIConfig:
    theme: str = 'DarkBlue3'
    poll_ms: int = 750
    window_title: str = 'Yeti Power Station'
    start_centered: bool = True
    emoji_on: str = '🟢'
    emoji_off: str = '🔴'
    show_age: bool = True
    status_prefix: str = 'Ready'
    reset_age_on_tick: bool = True   # reset “Last updated” on each successful poll


class YetiControllerApp(Loggable):
    """
    PySimpleGUI front-end for YetiController with a resizable Energy pane and a
    status bar that shows 'Last updated: hh:mm:ss ago'.

    Checkbox behavior (your requirement):
      - On click -> POST desired state -> re-read device state -> set checkbox to device's actual value.
    """

    K = type('K', (), {
        # Device info
        'LBL_NAME': '-LBL-NAME-',
        'LBL_MODEL': '-LBL-MODEL-',
        'LBL_FW': '-LBL-FW-',
        'LBL_IP': '-LBL-IP-',
        # Toggles
        'AC_CB': '-AC-CB-',
        'USB_CB': '-USB-CB-',
        'BACKLIGHT_CB': '-BL-CB-',
        # Indicators
        'LBL_CHARGING': '-LBL-CHG-',
        'LBL_SOC': '-LBL-SOC-',
        # Energy
        'E_WIN': '-E-WIN-',
        'E_AIN': '-E-AIN-',
        'E_WOUT': '-E-WOUT-',
        'E_AOUT': '-E-AOUT-',
        'E_VOLTS': '-E-VOLTS-',
        'E_WH_STORED': '-E-WH-STORED-',
        'E_WH_OUT': '-E-WH-OUT-',
        'E_TEMP': '-E-TEMP-',
        'E_TTEF': '-E-TTEF-',
        'E_INPUT': '-E-INPUT-',
        # Controls
        'REFRESH': '-REFRESH-',
        'STUB_IN': '-STUB-IN-',
        'APPLY_STUB': '-APPLY-STUB-',
        # Footer
        'STATUS_BAR': '-STATUS-BAR-',
    })

    def __init__(self, controller, config: Optional[UIConfig] = None):
        super().__init__(MOD_LOGGER)
        self.ctrl = controller
        self.cfg = config or UIConfig()
        sg.theme(self.cfg.theme)  # set once; see docs for themes. :contentReference[oaicite:1]{index=1}
        self.window = self._build_window()
        self._last_update_ts: float = 0.0

    # ---------- UI ----------
    def _build_window(self) -> sg.Window:
        K = self.K

        # Left pane: Device info + Toggles + Indicators
        info_frame = sg.Frame(
            'Device',
            [
                [sg.Text('Name:', size=(12, 1)), sg.Text('', key=K.LBL_NAME, size=(30, 1))],
                [sg.Text('Model:', size=(12, 1)), sg.Text('', key=K.LBL_MODEL, size=(30, 1))],
                [sg.Text('Firmware:', size=(12, 1)), sg.Text('', key=K.LBL_FW, size=(30, 1))],
                [sg.Text('IP:', size=(12,  1)), sg.Text('', key=K.LBL_IP, size=(30, 1))],
            ],
            expand_x=True
        )

        toggles_frame = sg.Frame(
            'Toggles',
            [
                [sg.Checkbox('AC Port', key=K.AC_CB, enable_events=True)],
                [sg.Checkbox('USB Port', key=K.USB_CB, enable_events=True)],
                [sg.Checkbox('Backlight', key=K.BACKLIGHT_CB, enable_events=True)],
            ],
        )

        indicators_frame = sg.Frame(
            'Indicators',
            [
                [sg.Text('Charging:'), sg.Text('', key=K.LBL_CHARGING, size=(3, 1))],
                [sg.Text('State of Charge:'), sg.Text('—', key=K.LBL_SOC, size=(8, 1))],
            ],
        )

        left_col = sg.Column(
            [[info_frame],
             [toggles_frame, indicators_frame]],
            expand_x=True, expand_y=True
        )

        # Right pane: Energy
        energy_grid = [
            [sg.Text('Watts In:'),     sg.Text('—', key=K.E_WIN,       size=(10, 1)),
             sg.Text('Amps In:'),      sg.Text('—', key=K.E_AIN,       size=(10, 1))],
            [sg.Text('Watts Out:'),    sg.Text('—', key=K.E_WOUT,      size=(10, 1)),
             sg.Text('Amps Out:'),     sg.Text('—', key=K.E_AOUT,      size=(10, 1))],
            [sg.Text('Volts:'),        sg.Text('—', key=K.E_VOLTS,     size=(10, 1)),
             sg.Text('Wh Stored:'),    sg.Text('—', key=K.E_WH_STORED, size=(10, 1))],
            [sg.Text('Wh Out:'),       sg.Text('—', key=K.E_WH_OUT,    size=(10, 1)),
             sg.Text('Temp:'),         sg.Text('—', key=K.E_TEMP,      size=(10, 1))],
            [sg.Text('Time To Empty/Full:'), sg.Text('—', key=K.E_TTEF, size=(12, 1)),
             sg.Text('Input Detected:'),     sg.Text('—', key=K.E_INPUT, size=(8, 1))],
        ]
        energy_frame = sg.Frame('Energy', energy_grid, expand_x=True, expand_y=True)
        right_col = sg.Column([[energy_frame]], expand_x=True, expand_y=True)

        # Resizable split pane
        main_pane = sg.Pane(
            [left_col, right_col],
            orientation='h',  # draggable divider between panes. :contentReference[oaicite:2]{index=2}
            show_handle=True,
            expand_x=True,
            expand_y=True,
            relief=sg.RELIEF_FLAT,
        )

        # Controls + status bar
        controls_row = [
            sg.Input(self.ctrl.stub, key=K.STUB_IN, size=(42, 1)),
            sg.Button('Apply Stub', key=K.APPLY_STUB),
            sg.Button('Refresh Now', key=K.REFRESH),
        ]
        status_bar = [
            [sg.Text(self.cfg.status_prefix, key=K.STATUS_BAR, size=(100, 1), text_color='yellow',
                     pad=((0, 0), (6, 0)))]
        ]

        layout = [
            [main_pane],
            [sg.HSeparator()],
            controls_row,
            status_bar,
        ]

        return sg.Window(
            self.cfg.window_title,
            layout,
            finalize=True,
            location=(None, None) if self.cfg.start_centered else (100, 100),
            resizable=True,
        )

    # ---------- Helpers ----------
    def _bool_emoji(self, v: bool) -> str:
        return self.cfg.emoji_on if v else self.cfg.emoji_off

    def _safe(self, fn, on_error: str) -> Any:
        try:
            return fn()
        except Exception as e:
            self._set_status(f'{on_error}: {e}')
            self.logger.error('%s\n%s', on_error, traceback.format_exc())
            return None

    def _set_status(self, banner: str, reset_age: bool = False) -> None:
        if reset_age:
            self._last_update_ts = time.time()
        self.window[self.K.STATUS_BAR].update(banner)

    def _compose_with_age(self, banner_text: str) -> str:
        if not self.cfg.show_age or self._last_update_ts == 0:
            return banner_text
        age_seconds = max(0, int(time.time() - self._last_update_ts))
        hh = age_seconds // 3600
        mm = (age_seconds % 3600) // 60
        ss = age_seconds % 60
        return f'{banner_text} | Last updated: {hh:02d}:{mm:02d}:{ss:02d} ago'

    def _tick_age(self):
        current = self.window[self.K.STATUS_BAR].get()
        base = current.split(' | Last updated: ')[0]
        self.window[self.K.STATUS_BAR].update(self._compose_with_age(base))

    def _pull_state(self) -> Optional[Box]:
        state = self._safe(lambda: self.ctrl.state, 'Failed to fetch state')
        if state and self.cfg.reset_age_on_tick:
            self._last_update_ts = time.time()
        return state

    def _push_device_info(self):
        info = self._safe(lambda: self.ctrl.device_info, 'Failed to fetch device info')
        if not info:
            return
        self.window[self.K.LBL_NAME].update(info.get('name', '—'))
        self.window[self.K.LBL_MODEL].update(info.get('model', '—'))
        self.window[self.K.LBL_FW].update(info.get('firmwareVersion', '—'))
        self.window[self.K.LBL_IP].update(self.ctrl.ip_address or '—')

    def _push_toggles(self, state: Optional[Box] = None):
        log = self.method_logger
        # Prefer one snapshot to avoid extra calls
        if state is not None:
            ac = bool(state.get('acPortStatus', self.ctrl.ac_port_state))
            usb = bool(state.get('usbPortStatus', self.ctrl.usb_port_state))
            bl = bool(state.get('backlight', self.ctrl.backlight_state))
            log.debug(f'Status for: | ac: {ac} | usb: {usb} | bl: {bl}')
            time.sleep(2)
            state = self.ctrl.state
            ac = bool(state.get('acPortStatus', self.ctrl.ac_port_state))
            usb = bool(state.get('usbPortStatus', self.ctrl.usb_port_state))
            bl = bool(state.get('backlight', self.ctrl.backlight_state))
            log.debug(f'Status for: | ac: {ac} | usb: {usb} | bl: {bl}')
        else:
            ac = self.ctrl.ac_port_state
            usb = self.ctrl.usb_port_state
            bl = self.ctrl.backlight_state
        # Standard PSG update pattern. :contentReference[oaicite:3]{index=3}
        self.window[self.K.AC_CB].update(value=ac)
        self.window[self.K.USB_CB].update(value=usb)
        self.window[self.K.BACKLIGHT_CB].update(value=bl)

    def _push_indicators_from_state(self, state: Box):
        chg = bool(state.get('isCharging', 0))
        soc = state.get('soc') or state.get('socPercent') or state.get('percentFull') or state.get('batteryPercent')
        self.window[self.K.LBL_CHARGING].update(self._bool_emoji(chg))
        self.window[self.K.LBL_SOC].update(f'{int(soc)}%' if isinstance(soc, (int, float)) else '—')

    def _fmt(self, v: Any, suffix: str = '') -> str:
        if v is None:
            return '—'
        try:
            if isinstance(v, (int, float)):
                return f'{v}{suffix}'
            return str(v)
        except Exception:
            return '—'

    def _push_energy_from_state(self, state: Box):
        self.window[self.K.E_WIN].update(self._fmt(state.get('wattsIn'), ' W'))
        self.window[self.K.E_AIN].update(self._fmt(state.get('ampsIn'), ' A'))
        self.window[self.K.E_WOUT].update(self._fmt(state.get('wattsOut'), ' W'))
        self.window[self.K.E_AOUT].update(self._fmt(state.get('ampsOut'), ' A'))
        self.window[self.K.E_VOLTS].update(self._fmt(state.get('volts'), ' V'))
        self.window[self.K.E_WH_STORED].update(self._fmt(state.get('whStored'), ' Wh'))
        self.window[self.K.E_WH_OUT].update(self._fmt(state.get('whOut'), ' Wh'))
        self.window[self.K.E_TEMP].update(self._fmt(state.get('temperature'), ' °C'))
        self.window[self.K.E_TTEF].update(self._fmt(state.get('timeToEmptyFull'), ' min'))
        self.window[self.K.E_INPUT].update('Yes' if bool(state.get('inputDetected', 0)) else 'No')

    def _refresh_all(self, banner: str = 'Data refreshed.'):
        self._push_device_info()
        state = self._pull_state()
        if state:
            self._push_toggles(state)
            self._push_indicators_from_state(state)
            self._push_energy_from_state(state)
        else:
            self._push_toggles(None)
        self._set_status(banner, reset_age=True)

    # ---------- Toggle apply: write -> re-read -> reflect ----------
    def _apply_toggle(self, key, desired: bool):
        """
        Apply a toggle change and then re-sync from the device.

        We:
          1) disable the clicked checkbox (avoid double taps)
          2) call the appropriate property setter
          3) re-fetch state
          4) set checkboxes to actual device values
        """
        # Map UI key -> (human_label, state_field, setter)
        mapping = {
            self.K.AC_CB: ('AC Port', 'acPortStatus', lambda v: setattr(self.ctrl, 'ac_port_state', v)),
            self.K.USB_CB: ('USB Port', 'usbPortStatus', lambda v: setattr(self.ctrl, 'usb_port_state', v)),
            self.K.BACKLIGHT_CB: ('Backlight', 'backlight', lambda v: setattr(self.ctrl, 'backlight_state', v)),
        }
        label, state_field, setter = mapping[key]

        # Disable the checkbox while we talk to the device (PSG pattern: update/disable). :contentReference[oaicite:4]{index=4}
        self.window[key].update(disabled=True)
        try:
            setter(desired)  # write intent
            state = self._pull_state()  # fresh snapshot (also resets age if configured)
            actual = None
            if state:
                actual = bool(state.get(state_field))
                # Ensure *all* toggles mirror device
                self._push_toggles(state)
            else:
                # Fallback to controller property if state fetch failed
                actual = {
                    self.K.AC_CB: self.ctrl.ac_port_state,
                    self.K.USB_CB: self.ctrl.usb_port_state,
                    self.K.BACKLIGHT_CB: self.ctrl.backlight_state,
                }[key]

            # Status reflects both requested and device result
            self._set_status(f'{label}: requested {desired}, device now {actual}', reset_age=True)
        except Exception as e:
            self._set_status(f'{label}: failed to set -> {e}')
        finally:
            self.window[key].update(disabled=False)

    # ---------- Main loop ----------
    def run(self):
        # Initial pull + start age timer
        self._refresh_all(banner='Connected. Polling started.')
        while True:
            # Timed read pattern keeps UI responsive while polling. :contentReference[oaicite:5]{index=5}
            event, values = self.window.read(timeout=self.cfg.poll_ms)
            if event in (sg.WINDOW_CLOSED, 'Exit'):
                break

            if event == self.K.REFRESH:
                self._refresh_all(banner='Manual refresh.')
                continue

            if event == self.K.APPLY_STUB:
                new_stub = self.window[self.K.STUB_IN].get().strip()
                try:
                    self.ctrl.stub = new_stub
                    self._refresh_all(banner=f'Stub set to {self.ctrl.stub}')
                except Exception as e:
                    self._set_status(f'Failed to set stub: {e}')
                continue

            if event in (self.K.AC_CB, self.K.USB_CB, self.K.BACKLIGHT_CB):
                # Write -> re-read -> ensure checkbox mirrors device
                self._apply_toggle(event, bool(values[event]))
                continue

            if event == sg.TIMEOUT_KEY:
                # Single snapshot per tick; update indicators + energy, then tick age
                state = self._pull_state()
                if state:
                    self._push_indicators_from_state(state)
                    self._push_energy_from_state(state)
                self._tick_age()

        self.window.close()


# ------------------ Entrypoint ------------------
if __name__ == '__main__':
    from gz_yeti_pps.controller import YetiController  # replace with your actual import
    controller = YetiController()
    app = YetiControllerApp(controller, UIConfig(theme='DarkBlue3', poll_ms=750))
    app.run()
