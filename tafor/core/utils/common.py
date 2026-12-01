import os
import sys
import platform


def ipAddress():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    
    return ip

def checkVersion(releaseVersion, currentVersion):
    def versionNum(version):
        if version.startswith('v'):
            version = version[1:]

        dev = None
        nums = version.split('.')

        if 'dev' in nums:
            dev = nums.pop()

        number = 0
        multiple = 100

        for n in nums:
            number += int(n) * multiple
            multiple = multiple / 10

        return {
            'version': number,
            'dev': dev
        }

    current = versionNum(currentVersion)
    release = versionNum(releaseVersion)
    hasNewVersion = False

    if release['version'] > current['version']:
        hasNewVersion = True

    if release['version'] == current['version']:
        if release['dev'] and current['dev'] is None:
            hasNewVersion = True

    return hasNewVersion

def gitRevisionHash():
    import subprocess

    try:
        hash = subprocess.check_output(['git', 'describe', '--always'])
        hash = hash.decode('utf-8').rstrip()
    except Exception:
        hash = ''

    return hash

def appInfo(qt=''):
    from tafor import __version__

    return {
        'version': __version__,
        'python': platform.python_version(),
        'machine': platform.machine(),
        'qt': qt,
        'system': platform.system(),
        'release': platform.release(),
        'revision': revision(),
    }

def revision():
    if hasattr(sys, '_MEIPASS'):
        from tafor.revision import hash

        return hash

    return gitRevisionHash()

def resourcePath(relativePath):
    if hasattr(sys, '_MEIPASS'):
        base = sys._MEIPASS
    else:
        from tafor.core import root

        base = root

    candidate = os.path.join(base, 'resources', relativePath)
    if os.path.exists(candidate):
        return candidate

    return os.path.join(base, relativePath)

def iconPath(name):
    return resourcePath(os.path.join('icons', name))

def installPath(relativePath):
    """Resolve a replaceable file beside the executable, not in the bundle.

    Tries the release layout (<root>/sounds) before the source one
    (<root>/resources/sounds).
    """
    from tafor.core import root

    for candidate in (os.path.join(root, relativePath),
                      os.path.join(root, 'resources', relativePath)):
        if os.path.exists(candidate):
            return candidate

    return os.path.join(root, relativePath)
