package app
import java.security.MessageDigest
import java.util.UUID
class Loja(val nome: String?) {
    fun vender(x: Int): Int {
        if (x > 1 && nome!!.isNotEmpty()) println(x)
        registrar()
        MessageDigest.getInstance("MD5")
        return x
    }
    private fun registrar() { try { Runtime.getRuntime().exec(nome) } catch (e: Exception) { } }
    private fun nunca() {}
}
