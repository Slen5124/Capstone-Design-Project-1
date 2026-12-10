(() => {
  const formatters = new Map();

  function read(timeZone, now = new Date(), baseZone = 'Asia/Seoul') {
    const locale = window.AlohaI18n?.locale?.() === 'en-US' ? 'en-US' : 'ko-KR';
    const korea = parts('Asia/Seoul', now, locale).stamp;
    const local = timeZone ? parts(timeZone, now, locale) : null;
    const base = parts(baseZone, now, locale);
    const offset = zone => {
      if (!zone || !parts(zone, now, locale)) return '';
      const name = new Intl.DateTimeFormat('en', {timeZone:zone,timeZoneName:'longOffset'}).formatToParts(now).find(p=>p.type==='timeZoneName').value;
      return name === 'GMT' ? 'UTC+00:00' : name.replace('GMT','UTC');
    };
    return { local: local?.stamp ?? null, korea, base:base?.stamp ?? null,
      offset:offset(timeZone),baseOffset:offset(baseZone),zoneName: local?.zoneName ?? '', iso: now.toISOString() };
  }

  function parts(timeZone, now, locale) {
    const key = locale + '|' + timeZone;
    if (!formatters.has(key)) {
      try {
        formatters.set(key, new Intl.DateTimeFormat(locale, {
          timeZone, timeZoneName: 'longGeneric', month: '2-digit', day: '2-digit',
          hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
        }));
      } catch (error) {
        if (!(error instanceof RangeError)) throw error;
        return null;
      }
    }
    const { month, day, hour, minute, timeZoneName } = Object.fromEntries(
      formatters.get(key).formatToParts(now).map(({ type, value }) => [type, value]),
    );
    return { stamp: `${month}.${day} ${hour}:${minute}`, zoneName: timeZoneName };
  }

  window.SiteTime = { read };
})();
