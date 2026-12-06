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
    def parseVersion(version):
        if version.startswith('v'):
            version = version[1:]

        parts = version.split('.')
        isDev = False

        if parts and parts[-1] == 'dev':
            isDev = True
            parts.pop()

        if not parts:
            raise ValueError('Invalid version: {!r}'.format(version))

        nums = [int(n) for n in parts]
        if any(n < 0 for n in nums):
            raise ValueError('Invalid version: {!r}'.format(version))

        while len(nums) > 1 and nums[-1] == 0:
            nums.pop()

        return (tuple(nums), not isDev)

    return parseVersion(releaseVersion) > parseVersion(currentVersion)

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
