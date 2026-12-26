export async function get(path, params = {}, signal) {
    const query = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null));
    const response = await fetch(`/api/${path}${query.size ? `?${query}` : ''}`, { signal });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
}
