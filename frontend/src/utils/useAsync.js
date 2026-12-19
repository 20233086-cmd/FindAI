import { useCallback, useEffect, useRef, useState } from 'react';

/** Gọi hàm bất đồng bộ khi deps đổi; trả về {data, loading, error, reload}. Bỏ qua kết quả cũ. */
export function useAsync(fn, deps, enabled = true) {
  const [state, setState] = useState({ data: null, loading: enabled, error: null });
  const seq = useRef(0);
  const run = useCallback(() => {
    const id = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    return Promise.resolve()
      .then(fn)
      .then((data) => { if (id === seq.current) setState({ data, loading: false, error: null }); })
      .catch((error) => { if (id === seq.current) setState({ data: null, loading: false, error }); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  useEffect(() => {
    if (enabled) run();
    else setState({ data: null, loading: false, error: null });
  }, [run, enabled]);
  return { ...state, reload: run };
}
