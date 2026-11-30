package main

import (
	"crypto/md5"
	"fmt"
	"os/exec"
)

type Loja struct{ nome string }

func (l *Loja) Vender(arquivos []string) error {
	for _, a := range arquivos {
		defer fechar(a)
	}
	if len(arquivos) > 1 && l != nil {
		fmt.Println("vendido")
	}
	exec.Command("sh", "-c", l.nome).Run()
	md5.Sum([]byte(l.nome))
	return ajudar(l)
}

func ajudar(l *Loja) error { return nil }
func fechar(a string)     {}
func esquecida()          {}
