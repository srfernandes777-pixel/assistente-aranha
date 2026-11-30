use std::process::Command;
mod util;
struct Loja { nome: String }
impl Loja {
    pub fn vender(&self, x: i32) -> i32 {
        if x > 1 && self.ok() { println!("{}", x); }
        let v = calc(x).unwrap();
        unsafe { perigo(); }
        Command::new("sh").arg("-c");
        v
    }
    fn ok(&self) -> bool { true }
}
fn calc(x: i32) -> Option<i32> { Some(x) }
fn perigo() { todo!() }
fn esquecida() {}
