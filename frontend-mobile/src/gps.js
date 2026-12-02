export function watchPosition(onPosition, onError) {
  if (!navigator.geolocation) {
    onError?.('La géolocalisation n’est pas disponible.')
    return () => {}
  }
  const id = navigator.geolocation.watchPosition(
    (p) => onPosition({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy, speed: p.coords.speed }),
    (e) => onError?.(e.message),
    { enableHighAccuracy: true, maximumAge: 3000, timeout: 10000 }
  )
  return () => navigator.geolocation.clearWatch(id)
}

export function haversine(lat1, lng1, lat2, lng2) {
  const R = 6371000, rad = Math.PI / 180
  const dLat = (lat2 - lat1) * rad, dLng = (lng2 - lng1) * rad
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLng / 2) ** 2
  return 2 * R * Math.asin(Math.sqrt(a))
}

export function nearestCompatibleBin(position, bins, category) {
  return bins
    .filter((b) => b.status === 'disponible' && (!category || b.accepted_categories?.includes(category)))
    .map((b) => ({ ...b, distance: haversine(position.lat, position.lng, b.lat, b.lng) }))
    .sort((a, b) => a.distance - b.distance)[0] || null
}
