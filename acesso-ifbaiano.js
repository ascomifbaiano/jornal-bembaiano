/* Acessibilidade comum: alto contraste e tamanho da fonte, com a escolha guardada no navegador. */
(function () {
    const raiz = document.documentElement;

    function aplicarContraste(ligado) {
        if (ligado) raiz.setAttribute('data-mode', 'alto-contraste');
        else raiz.removeAttribute('data-mode');
        const botao = document.getElementById('btn-contraste');
        if (botao) botao.setAttribute('aria-pressed', String(ligado));
        document.dispatchEvent(new CustomEvent('contraste-alterado'));
    }

    function aplicarFonte(escala) {
        raiz.style.fontSize = escala + '%';
        localStorage.setItem('if-fonte', String(escala));
    }

    window.alternarContraste = function () {
        const ligado = raiz.getAttribute('data-mode') !== 'alto-contraste';
        localStorage.setItem('if-contraste', ligado ? '1' : '0');
        aplicarContraste(ligado);
    };

    window.ajustarFonte = function (passo) {
        const atual = Number(localStorage.getItem('if-fonte')) || 100;
        aplicarFonte(passo === 0 ? 100 : Math.min(135, Math.max(90, atual + passo)));
    };

    aplicarContraste(localStorage.getItem('if-contraste') === '1');
    aplicarFonte(Number(localStorage.getItem('if-fonte')) || 100);
})();
