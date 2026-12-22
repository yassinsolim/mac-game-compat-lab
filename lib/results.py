# what the report scripts share: reading logs, keeping personal data out of results, percentiles, the result file.
import getpass, json, os, re


def scrub(text):
    # results are committed, so keep the home folder and the user name out of anything taken from a log or the screen
    home = os.path.expanduser("~")
    for path in (home, home.replace("/", "\\")):
        # not the start of a longer name: /Users/bob is no part of /Users/bobby
        text = re.sub(re.escape(path) + r"(?![\w-])", "~", text)
    # what the store's launcher passes on the command line: the account, and on an online start a sign-in code.
    # a value with a space in it is quoted, either by itself or together with its name.
    secret = r"(-AUTH_PASSWORD|-AUTH_LOGIN|-epicusername|-epicuserid)="
    text = re.sub(r"(?i)([\"'])%s[^\"'\r\n]*\1" % secret, r"\1\2=\1", text)
    text = re.sub(r"(?i)%s(\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s\"'<]*)" % secret, r"\1=", text)
    # ids of accounts, machines and store entries are 32 hex digits (unreal's crash reporter shows one)
    text = re.sub(r"\b[0-9a-fA-F]{32}\b", "<id>", text)
    # the windows side has its own user folder, C:\users\<name>
    return re.sub(r"(?i)(?<=[\\/])%s(?=[\\/\s\"',;:)\]]|$)" % re.escape(getpass.getuser()), "user", text, flags=re.M)


def read_log(path):
    # the text of a log or settings file, scrubbed, with plain line ends. empty when there is no such file.
    if not path or not os.path.isfile(path):
        return ""
    with open(path, "rb") as f:
        data = f.read()
    # unreal writes utf-16 when the text has non-ascii characters
    utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")
    text = data.decode("utf-16" if utf16 else "utf-8", errors="replace")
    return scrub(re.sub("\r\n?", "\n", text))


def percentile(ordered, p, digits):
    # of a sorted list. the godot probe picks its values the same way.
    if not ordered:
        return None
    return round(ordered[min(len(ordered) - 1, int(len(ordered) * p))], digits)


def write_result(path, result):
    # the text is complete before the file is opened, so an error cannot leave half a result.
    # NaN is not json, and the web and jq refuse a file that has it.
    text = json.dumps(result, indent=2, allow_nan=False)
    with open(path, "w") as f:
        f.write(text + "\n")
