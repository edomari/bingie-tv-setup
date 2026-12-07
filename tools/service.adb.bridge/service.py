import os, time, xbmc, xbmcvfs

CMD = xbmcvfs.translatePath('special://temp/adb_cmd.txt')
OUT = xbmcvfs.translatePath('special://temp/adb_out.txt')


def run(line):
    line = line.strip()
    if not line:
        return None
    if line.startswith('{'):
        return xbmc.executeJSONRPC(line)
    if line.startswith('sleep '):
        time.sleep(float(line[6:]))
        return 'slept'
    if line.startswith('cond '):
        return str(xbmc.getCondVisibility(line[5:]))
    if line.startswith('info '):
        return xbmc.getInfoLabel(line[5:])
    xbmc.executebuiltin(line, True)
    return 'ok'


monitor = xbmc.Monitor()
while not monitor.waitForAbort(1):
    if not os.path.exists(CMD):
        continue
    try:
        with open(CMD) as f:
            lines = f.readlines()
        os.remove(CMD)
    except Exception as e:
        xbmc.log('adb.bridge read error %s' % e, xbmc.LOGERROR)
        continue
    res = []
    for line in lines:
        try:
            r = run(line)
        except Exception as e:
            r = 'ERROR %s' % e
        if r is not None:
            res.append('>> %s\n%s\n' % (line.strip(), r))
    with open(OUT, 'a') as f:
        f.write(''.join(res))
