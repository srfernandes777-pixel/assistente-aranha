package app;
import java.security.MessageDigest;
import java.util.List;
public class Servico {
    private String password = "SuperSenha123";
    public Servico() {}
    public void salvar(String nome, Statement stmt) throws Exception {
        if (nome == "admin") { System.out.println("oi"); }
        stmt.executeQuery("SELECT * FROM usuarios WHERE nome = '" + nome + "'");
        MessageDigest md = MessageDigest.getInstance("MD5");
        try { Runtime.getRuntime().exec(nome); } catch (Exception e) { }
        validar(nome);
    }
    private boolean validar(String s) { return s != null && !s.isEmpty(); }
}
interface Repo { void salvar(); }
