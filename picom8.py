"""The Pico running picom8: the A5 route with no host link at all.

This is not a driver and it drives nothing. The firmware is Elcomsoft's picom8, a closed UF2 built
in 2022 whose own strings say so (`[picom8] --- picom8 start ----`, `Sep 18 2022`), and it has no
CDC and no serial console: the Pico is the phone's USB host and the computer only supplies power.
There is no port to open, nothing to send, and no line to read back, which is why arduino_a5.py is
left alone and this section is instructions plus the check that already exists on the device side.

What the section can honestly say, it says:

  * which image to flash, from the same five-model table the Arduino path uses, so the two options
    cannot disagree about what a model is;
  * how the board is wired and what the LED means, which is all the feedback this rig gives;
  * what to do next: move the phone to the computer, where the app reads the serial number and
    waits for `PWND:[checkm8]`.

The firmware is not shipped with the application. It is someone else's closed binary with no
licence, and putting it inside an installer that is distributed is a different act from holding a
copy in a private repository, so the section names the file and where it comes from instead.
"""
import arduino_a5

BOARD = 'picom8'

# The CPID the sketch's table selects, and the image that carries it. Both sides of this line come
# from the firmware's own coverage (8940, 8942, 8945) and from arduino_a5.MODELS.
CPID_IMAGE = {'A5_8940': '8940.uf2', 'A5_8942': '8942.uf2', 'A5_8945': '8945.uf2'}

WHERE = 'https://github.com/w5fy4stvm9-cpu/checkm8-a5-pico'

# The LED is the only feedback: no console, no port, nothing on the PC side to watch.
LED = (
    {'key': 'waiting', 'blink': '1s'},
    {'key': 'working', 'blink': 'fast'},
    {'key': 'done', 'blink': '0.5s'},
    {'key': 'not-dfu', 'blink': 'double'},
)


def boards():
    """The entry the board picker shows, shaped like the usbliter8 boards beside it."""
    return [{'key': BOARD, 'label': 'Pico (picom8, без COM-порта)', 'chip': 'RP2040',
             'image': '8940 / 8942 / 8945', 'note': 'no-host-link'}]


def models():
    """The five A5 models, each with the CPID and the image the firmware wants for it."""
    out = []
    for model in arduino_a5.MODELS:
        image = CPID_IMAGE.get(model['cpid'], '')
        out.append({'key': model['key'], 'label': model['label'],
                    'cpid': model['cpid'], 'image': image})
    return out


def plan(model_key):
    """What to flash and what to do for one model, or None when the model is not one of the five."""
    for model in models():
        if model['key'] == model_key:
            return dict(model, where=WHERE, led=list(LED))
    return None


def info():
    """Everything the section needs, so the page renders without a second round trip."""
    return {'key': BOARD, 'where': WHERE, 'models': models(), 'led': list(LED)}
