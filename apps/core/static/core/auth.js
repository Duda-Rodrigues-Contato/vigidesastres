// Telas de acesso: mostrar/ocultar senha, aviso de Caps Lock, força da senha,
// conferência da confirmação, máscara de telefone e botão "carregando" ao enviar.
(function () {
  const icone = (nome) => `<i data-lucide="${nome}" class="h-4 w-4"></i>`;
  const redesenhar = () => window.lucide && lucide.createIcons();

  // Mostrar / ocultar senha
  document.querySelectorAll("[data-mostrar-senha]").forEach((botao) => {
    botao.addEventListener("click", () => {
      const campo = document.getElementById(botao.dataset.mostrarSenha);
      const visivel = campo.type === "text";
      campo.type = visivel ? "password" : "text";
      botao.innerHTML = icone(visivel ? "eye" : "eye-off");
      botao.setAttribute("aria-label", visivel ? "Mostrar senha" : "Ocultar senha");
      redesenhar();
      campo.focus();
    });
  });

  // Aviso de Caps Lock nos campos de senha
  document.querySelectorAll('input[type="password"]').forEach((campo) => {
    const aviso = document.querySelector(`[data-capslock="${campo.id}"]`);
    if (!aviso) return;
    const conferir = (e) => aviso.classList.toggle("hidden", !(e.getModifierState && e.getModifierState("CapsLock")));
    campo.addEventListener("keyup", conferir);
    campo.addEventListener("keydown", conferir);
    campo.addEventListener("blur", () => aviso.classList.add("hidden"));
  });

  // Força da senha
  const NIVEIS = [
    { rotulo: "Muito fraca", cor: "#ef4444" },
    { rotulo: "Fraca", cor: "#f97316" },
    { rotulo: "Razoável", cor: "#eab308" },
    { rotulo: "Boa", cor: "#22c55e" },
    { rotulo: "Forte", cor: "#00A896" },
  ];
  function pontuar(s) {
    if (!s) return -1;
    let p = 0;
    if (s.length >= 8) p++;
    if (s.length >= 12) p++;
    if (/[a-z]/.test(s) && /[A-Z]/.test(s)) p++;
    if (/\d/.test(s)) p++;
    if (/[^A-Za-z0-9]/.test(s)) p++;
    if (s.length < 8) p = Math.min(p, 1);
    return Math.min(p, 4);
  }
  document.querySelectorAll("[data-forca]").forEach((campo) => {
    const caixa = document.querySelector(`[data-medidor="${campo.id}"]`);
    if (!caixa) return;
    const barras = caixa.querySelectorAll(".forca-barra");
    const rotulo = caixa.querySelector("[data-rotulo]");
    const regras = caixa.querySelectorAll("[data-regra]");
    const TESTES = {
      tamanho: (s) => s.length >= 8,
      maiuscula: (s) => /[a-z]/.test(s) && /[A-Z]/.test(s),
      numero: (s) => /\d/.test(s),
      simbolo: (s) => /[^A-Za-z0-9]/.test(s),
    };
    campo.addEventListener("input", () => {
      const s = campo.value, p = pontuar(s);
      barras.forEach((b, i) => (b.style.backgroundColor = p >= 0 && i <= p ? NIVEIS[p].cor : ""));
      rotulo.textContent = p >= 0 ? NIVEIS[p].rotulo : "Digite uma senha";
      rotulo.style.color = p >= 0 ? NIVEIS[p].cor : "";
      regras.forEach((r) => {
        const ok = TESTES[r.dataset.regra](s);
        r.classList.toggle("text-brand-teal", ok);
        r.classList.toggle("text-slate-400", !ok);
        r.querySelector("[data-marca]").innerHTML = icone(ok ? "check-circle-2" : "circle");
      });
      redesenhar();
      document.querySelectorAll(`[data-confirma="${campo.id}"]`).forEach((c) => c.dispatchEvent(new Event("input")));
    });
  });

  // Confirmação da senha
  document.querySelectorAll("[data-confirma]").forEach((campo) => {
    const original = document.getElementById(campo.dataset.confirma);
    const aviso = document.querySelector(`[data-conferencia="${campo.id}"]`);
    if (!original || !aviso) return;
    campo.addEventListener("input", () => {
      if (!campo.value) return aviso.classList.add("hidden");
      const ok = campo.value === original.value;
      aviso.classList.remove("hidden");
      aviso.className = `mt-1.5 flex items-center gap-1 text-xs font-medium ${ok ? "text-brand-teal" : "text-red-600"}`;
      aviso.innerHTML = icone(ok ? "check" : "x") + (ok ? "As senhas conferem" : "As senhas ainda não conferem");
      redesenhar();
    });
  });

  // Máscara de telefone: (81) 99999-9999
  document.querySelectorAll('[data-mascara="telefone"]').forEach((campo) => {
    campo.addEventListener("input", () => {
      const d = campo.value.replace(/\D/g, "").slice(0, 11);
      let v = d;
      if (d.length > 2) v = `(${d.slice(0, 2)}) ${d.slice(2)}`;
      if (d.length > 7) v = `(${d.slice(0, 2)}) ${d.slice(2, d.length - 4)}-${d.slice(-4)}`;
      campo.value = v;
    });
  });

  // Botão "carregando" ao enviar (evita duplo clique)
  document.querySelectorAll("form[data-carregando]").forEach((form) => {
    form.addEventListener("submit", () => {
      const botao = form.querySelector('button[type="submit"]');
      if (!botao) return;
      botao.disabled = true;
      botao.innerHTML = `<i data-lucide="loader-2" class="h-4 w-4 girando"></i>${form.dataset.carregando}`;
      redesenhar();
    });
  });

  // Mensagens somem sozinhas
  document.querySelectorAll("[data-some]").forEach((el) => {
    setTimeout(() => { el.style.transition = "opacity .4s"; el.style.opacity = "0"; setTimeout(() => el.remove(), 400); }, 6000);
  });
})();
