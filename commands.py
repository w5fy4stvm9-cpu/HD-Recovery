"""The console: the app's own operations, typed instead of clicked.

A command here is not a second implementation. Each one names one Studio method,
and that method is the same one the matching button calls, so a typed command and
a click cannot drift apart: `accounts <folder>` runs exactly what the button on the
Backups tab runs, and `restore --confirm` goes through the same owner confirmation
dialog as the restore button.

There is no shell in this module. Nothing here starts a process, opens a pipe,
runs an interpreter or hands text to the operating system. The verbs are the
app's own, and a word that is not one of them is refused rather than passed on.
"""
import shlex

from i18n import t

COMMANDS = [
    {'name': 'help', 'params': '[<command>]',
     'summary': 'Все команды и их параметры.'},
    {'name': 'status', 'params': '',
     'summary': 'Что известно о телефоне, плане и подписи прямо сейчас.'},
    {'name': 'device', 'params': '',
     'summary': 'Определить подключённый iPhone.'},
    {'name': 'log', 'params': '<file>',
     'summary': 'Прочитать журнал восстановления из файла.'},
    {'name': 'errors', 'params': '<code|line>',
     'summary': 'Найти код ошибки или строку журнала в справочнике.'},
    {'name': 'plan', 'params': '',
     'summary': 'Проверить журнал, IPSW и подпись Apple.'},
    {'name': 'signing', 'params': '',
     'summary': 'Показать результат последней проверки подписи.'},
    {'name': 'backup', 'params': '<folder>',
     'summary': 'Сделать зашифрованную локальную копию в указанной папке.'},
    {'name': 'accounts', 'params': '<folder> [--password <pass>]',
     'summary': 'Прочитать аккаунты и контакты из локальной копии.'},
    {'name': 'restore', 'params': '--confirm',
     'summary': 'Начать восстановление после того же подтверждения, что и кнопка.'},
]

FLAGS = {'--password': 'password', '--confirm': 'confirm'}
SWITCHES = {'--confirm'}


def names():
    return [command['name'] for command in COMMANDS]


def entry(name):
    for command in COMMANDS:
        if command['name'] == name:
            return dict(command, summary=t(command['summary']))
    return None


def help_entries():
    """The command table as the console shows it, each summary in the chosen language."""
    return [dict(command, summary=t(command['summary'])) for command in COMMANDS]


def parse(line):
    """One typed line into a command name, its arguments and its options."""
    words = shlex.split(line or '')
    if not words:
        raise ValueError('Пустая команда.')
    name = words[0].lower()
    arguments, options = [], {}
    index = 1
    while index < len(words):
        word = words[index]
        if word in FLAGS:
            if word in SWITCHES:
                options[FLAGS[word]] = True
                index += 1
            else:
                if index + 1 >= len(words):
                    raise ValueError('Нужно значение для параметра.')
                options[FLAGS[word]] = words[index + 1]
                index += 2
            continue
        if word.startswith('--'):
            raise ValueError('Неизвестный параметр команды.')
        arguments.append(word)
        index += 1
    return name, arguments, options


def _identity(text, **fields):
    return text.format(**fields) if fields else text


def run(line, handlers, tr=None):
    """Run one line against a table of handlers and answer in one shape."""
    tr = tr or _identity
    answer = {'line': str(line or '')[:400], 'ok': False}
    try:
        name, arguments, options = parse(line)
    except ValueError as error:
        answer['error'] = tr(str(error))
        return answer
    handler = handlers.get(name)
    if handler is None:
        answer['error'] = tr('Команда не найдена: {name}', name=name)
        answer['suggestion'] = ', '.join(names())
        return answer
    try:
        result = handler(*arguments, **options)
    except TypeError:
        answer['error'] = tr('Неверные параметры команды {name}.', name=name)
        answer['usage'] = entry(name)
        return answer
    except Exception as error:  # a refused command answers, it does not crash the window
        answer['error'] = str(error)[:300]
        return answer
    answer['ok'] = True
    answer['command'] = name
    answer['result'] = result
    # A command that ran but whose operation refused (a wrong password, a restore
    # without confirmation) is reported as a refusal, not as success.
    if isinstance(result, dict) and result.get('ok') is False:
        answer['ok'] = False
        answer['error'] = result.get('error') or tr('Команда не выполнена.')
    return answer
