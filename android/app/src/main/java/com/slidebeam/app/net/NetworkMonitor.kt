package com.slidebeam.app.net

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network

/**
 * Nudges the reconnect loop when the default network appears (Wi-Fi restored,
 * hotspot joined). Reconnect backoff stays in ConnectionManager.
 */
class NetworkMonitor(
    context: Context,
    private val onNetworkAvailable: () -> Unit,
) {
    private val manager = context.getSystemService(ConnectivityManager::class.java)
    private var registered = false

    private val callback = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) {
            onNetworkAvailable()
        }
    }

    fun start() {
        if (registered || manager == null) return
        try {
            manager.registerDefaultNetworkCallback(callback)
            registered = true
        } catch (_: Exception) {
            registered = false
        }
    }

    fun stop() {
        if (!registered) return
        try {
            manager?.unregisterNetworkCallback(callback)
        } catch (_: Exception) {
            // Already unregistered.
        }
        registered = false
    }
}
