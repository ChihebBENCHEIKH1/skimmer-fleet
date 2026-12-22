package fleet.queue

/** The other direction: from the server to one device. With MQTT this publishes to the same broker. */
fun interface DeviceLink {
    fun send(message: Message)
}
