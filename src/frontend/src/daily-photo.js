/* Small, side-effect-free photo routing helpers for the light daily-records projection. */
((root) => {
  const id = value => value === null || value === undefined || value === '' ? '' : String(value);
  const day = value => String(value || '').slice(0, 10);
  const inWeek = (item, start, end) => {
    const date = day(item?.observation_date || item?.date || item?.captured_at || item?.created_at);
    return !!date && (!start || date >= start) && (!end || date <= end);
  };
  const rejected = item => item?.review_state === 'rejected' || item?.display_phase === 'rejected' || item?.rejected === true;
  const photoId = item => {
    const direct = item?.photo_file_id;
    if (direct) return id(direct);
    const url = item?.recommendation_photo_download_url || item?.selected_photo_download_url || item?.photo_download_url;
    return url ? id(String(url).split('?')[0].split('/').at(-1)) : '';
  };
  const taskIds = item => {
    // Related/week/active IDs are schedule context, not evidence ownership.
    // Only an explicit primary/target mapping may supply a task thumbnail.
    const values = [item?.primary_task_id];
    for (const target of item?.targets || []) values.push(typeof target === 'string' ? target : target?.task_id);
    return new Set(values.map(id).filter(Boolean));
  };
  const sortDate = item => String(item?.captured_at || item?.observation_date || item?.date || item?.created_at || '');
  function usable(item, start, end) { return !!item && !rejected(item) && inWeek(item, start, end) && !!photoId(item); }
  function forTask(task, dailyItems, {start = '', end = ''} = {}) {
    const rejectedDaily = new Set((dailyItems || []).filter(item => rejected(item)).map(item => id(item.daily_record_id || item.daily_id || item.id)).filter(Boolean));
    for (const item of task?.observations || []) if (rejected(item)) rejectedDaily.add(id(item.daily_record_id || item.daily_id));
    const observations = (task?.observations || []).filter(item => item?.status === 'observed' && !rejected(item) &&
      !rejectedDaily.has(id(item.daily_record_id || item.daily_id)) && inWeek(item, start, end) && !!item.photo_file_id);
    observations.sort((a, b) => sortDate(a).localeCompare(sortDate(b)));
    if (observations.length) return id(observations.at(-1).photo_file_id);
    const taskId = id(task?.id || task?.task_id);
    const candidates = (dailyItems || []).filter(item => !rejectedDaily.has(id(item.daily_record_id || item.daily_id || item.id)) && usable(item, start, end) && taskIds(item).has(taskId));
    candidates.sort((a, b) => sortDate(a).localeCompare(sortDate(b)));
    return candidates.length ? photoId(candidates.at(-1)) : '';
  }
  function latest(dailyItems, {start = '', end = ''} = {}) {
    const candidates = (dailyItems || []).filter(item => usable(item, start, end));
    candidates.sort((a, b) => sortDate(a).localeCompare(sortDate(b)));
    const item = candidates.at(-1);
    return item ? {item, photoId: photoId(item), provisional: item.recommendation_is_provisional === true || item.display_phase === 'provisional'} : null;
  }
  // Processing/review state is shown in the review screen, not over the photo.
  function homeLabel() { return ''; }
  const model = {day, inWeek, rejected, photoId, taskIds, forTask, latest, homeLabel};
  if (typeof module !== 'undefined') module.exports = model;
  else root.AWSDailyPhoto = model;
})(typeof window === 'undefined' ? globalThis : window);
