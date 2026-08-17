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

  /** 处理arm对应的前端交互。 */
  function arm() {
    if (!active || running) return;
    timer = schedule(run, intervalMs);
  }

  /** 处理run对应的前端交互。 */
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

  /** 创建或保存start相关页面数据或交互。 */
  function start() {
    if (active) return;
    active = true;
    arm();
  }

  /** 关闭并释放stop相关页面数据或交互。 */
  function stop() {
    active = false;
    if (timer !== null) cancel(timer);
    timer = null;
  }

  /** 处理reset对应的前端交互。 */
  function reset() {
    if (!active) return;
    if (timer !== null) cancel(timer);
    timer = null;
    arm();
  }

  return { start, stop, reset };
}
