/**
 * 创建周期自动刷新器。
 * 调度器不访问页面元素，只保证暂停判断、请求互斥、错误隔离和生命周期。
 */
export function createAutoRefresh({
  intervalMs,
  refresh,
  shouldRefresh = () => true,
  onError = () => {},
  schedule = setTimeout,
  cancel = clearTimeout,
}) {
  let active = false;
  let running = false;
  let timer = null;

  function arm() {
    if (!active || running) return;
    timer = schedule(run, intervalMs);
  }

  async function run() {
    timer = null;
    if (!active || running) return;

    if (!shouldRefresh()) {
      arm();
      return;
    }

    running = true;
    try {
      await refresh();
    } catch (error) {
      onError(error);
    } finally {
      running = false;
      arm();
    }
  }

  function start() {
    if (active) return;
    active = true;
    arm();
  }

  function stop() {
    active = false;
    if (timer !== null) cancel(timer);
    timer = null;
  }

  function reset() {
    if (!active) return;
    if (timer !== null) cancel(timer);
    timer = null;
    arm();
  }

  return { start, stop, reset };
}
