(() => {
  const formatters = new Map();

  function read(timeZone, now = new Date(), baseZone = 'Asia/Seoul') {
    const korea = parts('Asia/Seoul', now).stamp;
    const local = timeZone ? parts(timeZone, now) : null;
    const base = parts(baseZone, now);
    const offset = zone => {
      if (!zone || !parts(zone, now)) return '';
      const name = new Intl.DateTimeFormat('en', {timeZone:zone,timeZoneName:'longOffset'}).formatToParts(now).find(p=>p.type==='timeZoneName').value;
      return name === 'GMT' ? 'UTC+00:00' : name.replace('GMT','UTC');
    };
    return { local: local?.stamp ?? null, korea, base:base?.stamp ?? null,
      offset:offset(timeZone),baseOffset:offset(baseZone),zoneName: local?.zoneName ?? '', iso: now.toISOString() };
  }

  function parts(timeZone, now) {
    if (!formatters.has(timeZone)) {
      try {
        formatters.set(timeZone, new Intl.DateTimeFormat('ko-KR', {
          timeZone, timeZoneName: 'longGeneric', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
        }));
      } catch (error) {
        if (!(error instanceof RangeError)) throw error;
        return null;
      }
    }
    const { month, day, hour, minute, timeZoneName } = Object.fromEntries(
      formatters.get(timeZone).formatToParts(now).map(({ type, value }) => [type, value]),
    );
    return { stamp: `${month}.${day} ${hour}:${minute}`, zoneName: timeZoneName };
  }

  window.SiteTime = { read };
})();
