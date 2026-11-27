package com.lyra.assistant.services

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.location.Address
import android.location.Geocoder
import android.location.Location
import androidx.core.content.ContextCompat
import com.google.android.gms.location.LocationServices
import com.google.android.gms.location.Priority
import com.google.android.gms.tasks.CancellationTokenSource
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withTimeoutOrNull
import java.net.URLEncoder
import java.util.Locale

data class Place(val lat: Double, val lon: Double, val label: String)

class LocationService(private val context: Context) {
    private val fused = LocationServices.getFusedLocationProviderClient(context)
    @Volatile var last: Location? = null
        private set

    fun hasPermission() = ContextCompat.checkSelfPermission(
        context, Manifest.permission.ACCESS_FINE_LOCATION
    ) == PackageManager.PERMISSION_GRANTED || ContextCompat.checkSelfPermission(
        context, Manifest.permission.ACCESS_COARSE_LOCATION
    ) == PackageManager.PERMISSION_GRANTED

    @SuppressLint("MissingPermission")
    suspend fun current(): Location? {
        if (!hasPermission()) return null
        val fresh = withTimeoutOrNull(8000) {
            try {
                fused.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, CancellationTokenSource().token).await()
            } catch (e: Exception) {
                null
            }
        }
        val loc = fresh ?: try { fused.lastLocation.await() } catch (e: Exception) { null }
        if (loc != null) last = loc
        return loc ?: last
    }

    @Suppress("DEPRECATION")
    fun describe(lat: Double, lon: Double): String {
        try {
            if (Geocoder.isPresent()) {
                val a: Address? = Geocoder(context, Locale.getDefault()).getFromLocation(lat, lon, 1)?.firstOrNull()
                if (a != null) {
                    return listOfNotNull(
                        a.thoroughfare?.let { listOfNotNull(a.subThoroughfare, it).joinToString(" ") },
                        a.subLocality, a.locality, a.adminArea, a.countryName
                    ).distinct().joinToString(", ")
                }
            }
        } catch (_: Exception) {
        }
        return try {
            Http.getJson("https://nominatim.openstreetmap.org/reverse?format=json&lat=$lat&lon=$lon&zoom=16")
                .optString("display_name", "%.4f, %.4f".format(lat, lon))
        } catch (e: Exception) {
            "%.4f, %.4f".format(lat, lon)
        }
    }

    /** Turns "SM Megamall" or "home" into coordinates, preferring results near you. */
    @Suppress("DEPRECATION")
    fun geocode(query: String, near: Location?): Place? {
        try {
            if (Geocoder.isPresent()) {
                val g = Geocoder(context, Locale.getDefault())
                val list = if (near != null) {
                    g.getFromLocationName(query, 5, near.latitude - 1.5, near.longitude - 1.5,
                        near.latitude + 1.5, near.longitude + 1.5)?.takeIf { it.isNotEmpty() }
                        ?: g.getFromLocationName(query, 5)
                } else g.getFromLocationName(query, 5)
                val best = list?.minByOrNull { a ->
                    if (near == null) 0f else FloatArray(1).also {
                        Location.distanceBetween(near.latitude, near.longitude, a.latitude, a.longitude, it)
                    }[0]
                }
                if (best != null) return Place(best.latitude, best.longitude, best.getAddressLine(0) ?: query)
            }
        } catch (_: Exception) {
        }
        return try {
            val q = URLEncoder.encode(query, "UTF-8")
            val bias = near?.let { "&viewbox=${it.longitude - 1},${it.latitude + 1},${it.longitude + 1},${it.latitude - 1}" } ?: ""
            val arr = Http.getJson("https://nominatim.openstreetmap.org/search?format=json&limit=1&q=$q$bias").getJSONArray("items")
            if (arr.length() == 0) null else arr.getJSONObject(0).let {
                Place(it.getString("lat").toDouble(), it.getString("lon").toDouble(), it.optString("display_name", query))
            }
        } catch (e: Exception) {
            null
        }
    }
}
