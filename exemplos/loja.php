<?php
namespace App;
use App\Models\User;
require_once "db.php";
class Loja {
    private $senha = "SuperSenha123";
    public function vender($id) {
        $r = mysqli_query($db, "SELECT * FROM p WHERE id = " . $id);
        if ($id == 1) { echo $_GET['nome']; }
        eval($id);
        $this->registrar($id);
        return new User();
    }
    private function registrar($x) { var_dump($x); }
    private function nunca() {}
}
