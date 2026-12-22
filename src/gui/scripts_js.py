SCRIPT_DIVISORIA = r"""
<script>
// Conversores HSV<->RGB do seletor de cor (ver _seletor_cor em
// renderizadores.py). Ficam FORA do DOMContentLoaded, presos em
// 'window', porque duas partes independentes precisam deles: o
// arraste do mouse aqui embaixo (iniciarSeletorCor) E o
// app.clientside_callback registrado em callbacks.py (que roda em
// outro momento, disparado pelo Dash, não por este listener).
window.wizzardCor = {
    hsvParaRgb: function (h, s, v) {
        h = ((h % 360) + 360) % 360;
        var c = v * s;
        var x = c * (1 - Math.abs((h / 60) % 2 - 1));
        var m = v - c;
        var rp, gp, bp;
        if (h < 60) { rp = c; gp = x; bp = 0; }
        else if (h < 120) { rp = x; gp = c; bp = 0; }
        else if (h < 180) { rp = 0; gp = c; bp = x; }
        else if (h < 240) { rp = 0; gp = x; bp = c; }
        else if (h < 300) { rp = x; gp = 0; bp = c; }
        else { rp = c; gp = 0; bp = x; }
        return {
            r: Math.round((rp + m) * 255),
            g: Math.round((gp + m) * 255),
            b: Math.round((bp + m) * 255),
        };
    },
    rgbParaHsv: function (r, g, b) {
        r /= 255; g /= 255; b /= 255;
        var max = Math.max(r, g, b), min = Math.min(r, g, b);
        var delta = max - min;
        var h = 0;
        if (delta !== 0) {
            if (max === r) h = 60 * (((g - b) / delta) % 6);
            else if (max === g) h = 60 * (((b - r) / delta) + 2);
            else h = 60 * (((r - g) / delta) + 4);
        }
        if (h < 0) h += 360;
        var s = max === 0 ? 0 : delta / max;
        var v = max;
        return { h: h, s: s, v: v };
    },
};

document.addEventListener('DOMContentLoaded', function () {
    // Liga um divisor arrastável (elemento com a classe '.divisor-resize') a
    // um painel-alvo, cujo 'width' é atualizado ao vivo durante o arraste.
    // As seções do rodapé acompanham (alinharRodape, abaixo).
    // 'calcularLargura(e)' decide a direção do cálculo (painel à esquerda
    // do cursor cresce com clientX crescente; painel à direita é o oposto).
    function habilitarDivisor(divisorId, painelAlvo, larguraMin, larguraMax, calcularLargura) {
        var divisor = document.getElementById(divisorId);
        if (!divisor || !painelAlvo) return;

        var arrastando = false;

        divisor.addEventListener('mousedown', function (e) {
            arrastando = true;
            divisor.classList.add('arrastando');
            document.body.style.cursor = 'col-resize';
            document.body.style.userSelect = 'none';
            e.preventDefault();
        });

        document.addEventListener('mousemove', function (e) {
            if (!arrastando) return;
            var novaLargura = calcularLargura(e);
            novaLargura = Math.max(larguraMin, Math.min(larguraMax, novaLargura));
            painelAlvo.style.width = novaLargura + 'px';
            alinharRodape();
        });

        document.addEventListener('mouseup', function () {
            if (!arrastando) return;
            arrastando = false;
            divisor.classList.remove('arrastando');
            document.body.style.cursor = 'default';
            document.body.style.userSelect = 'auto';
        });
    }

    // As seções do rodapé terminam onde terminam os painéis de cima. A da
    // esquerda vai da borda da janela até o fim da sidebar: cobre também a
    // barra e a árvore de arquivos.
    function alinharRodape() {
        var sidebar = document.querySelector('.sidebar');
        var painelDireito = document.querySelector('.painel-direito');
        var rodapeArquivo = document.getElementById('rodape-secao-arquivo');
        var rodapeEdit = document.getElementById('rodape-secao-edit');
        if (sidebar && rodapeArquivo) rodapeArquivo.style.width = sidebar.getBoundingClientRect().right + 'px';
        if (painelDireito && rodapeEdit) rodapeEdit.style.width = painelDireito.getBoundingClientRect().width + 'px';
    }
    window.addEventListener('wizzard-arvore', alinharRodape);

    // Menus da barra do topo ('.menubar-menu', layout.py). Clicar no nome
    // abre/fecha; com um menu aberto, passar o mouse em outro nome troca
    // (como num programa de desktop); clicar fora ou Esc fecha.
    // Itens com data-acao acionam o botão equivalente da barra de
    // ferramentas, então fazem o mesmo que ele (e seguem o disabled dele).
    var ACOES_MENU = {
        carregar: function () { return document.querySelector('#upload-arquivo input[type=file]'); },
        baixar: function () { return document.getElementById('exportar-dados'); }
    };
    function fecharMenus(exceto) {
        document.querySelectorAll('.menubar-menu.aberto').forEach(function (m) {
            if (m !== exceto) m.classList.remove('aberto');
        });
    }
    function abrirMenu(menu) {
        fecharMenus(menu);
        menu.querySelectorAll('.menubar-opcao[data-acao]').forEach(function (opcao) {
            var alvo = ACOES_MENU[opcao.dataset.acao] && ACOES_MENU[opcao.dataset.acao]();
            opcao.disabled = !alvo || alvo.disabled;
        });
        menu.classList.add('aberto');
    }
    document.addEventListener('click', function (e) {
        var nome = e.target.closest && e.target.closest('.menubar-menu > .menubar-item');
        if (nome) {
            var menu = nome.parentElement;
            if (menu.classList.contains('aberto')) menu.classList.remove('aberto'); else abrirMenu(menu);
            return;
        }
        var opcao = e.target.closest && e.target.closest('.menubar-opcao');
        if (opcao) {
            if (opcao.disabled) return;
            var pegar = ACOES_MENU[opcao.dataset.acao];
            var alvo = pegar && pegar();
            fecharMenus();
            if (alvo && !alvo.disabled) alvo.click();
            return;
        }
        if (!(e.target.closest && e.target.closest('.menubar-lista'))) fecharMenus();
    });
    document.addEventListener('mouseover', function (e) {
        var nome = e.target.closest && e.target.closest('.menubar-menu > .menubar-item');
        if (nome && document.querySelector('.menubar-menu.aberto') && !nome.parentElement.classList.contains('aberto')) {
            abrirMenu(nome.parentElement);
        }
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') fecharMenus(); });

    // Caixas em grade do painel (Marker, Style: _seletor_grade em
    // renderizadores.py): clicar no botão abre/fecha a grade (e fecha a
    // outra); escolher uma opção, clicar fora ou Esc fecha. O valor em si é
    // trocado por um callback (callbacks/edicao.py).
    document.addEventListener('click', function (e) {
        var alvo = e.target.closest ? e.target : null;
        if (!alvo) return;
        var gatilho = alvo.closest('.grade-gatilho');
        var aberto = document.querySelector('.grade-seletor.aberto');
        if (gatilho) {
            var seletor = gatilho.closest('.grade-seletor');
            if (gatilho.disabled || seletor.classList.contains('desabilitado')) return;
            if (aberto && aberto !== seletor) aberto.classList.remove('aberto');
            seletor.classList.toggle('aberto');
            return;
        }
        if (aberto && (alvo.closest('.grade-opcao') || !alvo.closest('.grade-opcoes'))) {
            aberto.classList.remove('aberto');
        }
    });
    document.addEventListener('keydown', function (e) {
        var aberto = document.querySelector('.grade-seletor.aberto');
        if (e.key === 'Escape' && aberto) aberto.classList.remove('aberto');
    });

    // Ctrl+Z desfaz, Ctrl+Y (ou Ctrl+Shift+Z) refaz: clicam nos itens do
    // menu Editar. Dentro de um campo de texto o atalho fica com o campo
    // (desfaz o que foi digitado), como em qualquer programa.
    document.addEventListener('keydown', function (e) {
        if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
        var tecla = (e.key || '').toLowerCase();
        var botao = null;
        if (tecla === 'z' && !e.shiftKey) botao = 'menu-desfazer';
        else if (tecla === 'y' || (tecla === 'z' && e.shiftKey)) botao = 'menu-refazer';
        if (!botao) return;
        var alvo = e.target;
        if (alvo && (alvo.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(alvo.tagName))) return;
        var el = document.getElementById(botao);
        if (!el) return;
        e.preventDefault();
        if (el.disabled) return;
        fecharMenus();
        el.click();
    });

    // Divisória da árvore de arquivos ('#arvore-divisor', arvore_arquivos.py):
    // com a árvore aberta, arrastar em qualquer ponto dela (menos no botão
    // do meio) muda a largura da árvore. A largura fica guardada no
    // navegador. Eventos delegados: a divisória pode ser redesenhada.
    var ARVORE_MIN = 180, ARVORE_MAX = 520, CHAVE_LARGURA = 'wizzard-arvore-largura';
    function aplicarLarguraArvore(largura) {
        var painel = document.getElementById('arvore-painel');
        if (!painel || !largura) return;
        largura = Math.max(ARVORE_MIN, Math.min(ARVORE_MAX, largura));
        painel.style.flexBasis = largura + 'px';
        return largura;
    }
    function larguraGuardada() {
        try { return parseInt(window.localStorage.getItem(CHAVE_LARGURA), 10) || null; } catch (e) { return null; }
    }
    var arrastandoArvore = false;
    document.addEventListener('mousedown', function (e) {
        var divisor = e.target.closest && e.target.closest('#arvore-divisor');
        if (!divisor || e.target.closest('#arvore-rebater') || !divisor.classList.contains('aberta')) return;
        arrastandoArvore = true;
        divisor.classList.add('arrastando');
        document.body.style.cursor = 'col-resize';
        document.body.style.userSelect = 'none';
        e.preventDefault();
    });
    document.addEventListener('mousemove', function (e) {
        if (!arrastandoArvore) return;
        var painel = document.getElementById('arvore-painel');
        if (!painel) return;
        var largura = aplicarLarguraArvore(e.clientX - painel.getBoundingClientRect().left);
        try { window.localStorage.setItem(CHAVE_LARGURA, largura); } catch (err) { /* sem storage: só nesta visita */ }
        alinharRodape();
    });
    document.addEventListener('mouseup', function () {
        if (!arrastandoArvore) return;
        arrastandoArvore = false;
        var divisor = document.getElementById('arvore-divisor');
        if (divisor) divisor.classList.remove('arrastando');
        document.body.style.cursor = 'default';
        document.body.style.userSelect = 'auto';
    });
    // Ao abrir (e ao carregar a página), volta à largura que a pessoa deixou.
    window.addEventListener('wizzard-arvore', function () { aplicarLarguraArvore(larguraGuardada()); alinharRodape(); });

    function iniciar() {
        var sidebar = document.querySelector('.sidebar');
        var painelDireito = document.querySelector('.painel-direito');
        var rodapeArquivo = document.getElementById('rodape-secao-arquivo');
        var rodapeEdit = document.getElementById('rodape-secao-edit');

        if (!sidebar || !painelDireito || !rodapeArquivo || !rodapeEdit) {
            setTimeout(iniciar, 300);
            return;
        }

        // Divisor esquerdo: sidebar (file menu) <-> centro.
        // Cresce pra direita conforme o cursor se afasta da borda esquerda
        // fixa da sidebar.
        habilitarDivisor('divisor-resize', sidebar, 200, 600, function (e) {
            return e.clientX - sidebar.getBoundingClientRect().left;
        });

        // Divisor direito: centro <-> painel-direito (edit menu).
        // O painel fica encostado na borda direita da janela, que não se
        // move — então a largura cresce conforme o cursor se afasta DELA
        // pra esquerda (direção oposta ao divisor da sidebar).
        // larguraMin = 300 (era 260) — precisa bater com o 'min-width'
        // de '.painel-direito' em edit_menu.css: abaixo disso a linha
        // 'Limits' (min/max + autoscale + cadeado, ver
        // _linha_limite_eixo em renderizadores.py) já não cabe sem
        // comprimir. Os dois valores (aqui e no CSS) precisam ficar
        // sincronizados manualmente — não há uma fonte única
        // compartilhada entre JS e CSS neste projeto.
        habilitarDivisor('divisor-resize-edit', painelDireito, 300, 560, function (e) {
            return painelDireito.getBoundingClientRect().right - e.clientX;
        });

        // Sincroniza a largura inicial das seções do rodapé com a dos
        // painéis assim que tudo estiver montado, caso os valores padrão
        // definidos em CSS (280px / 260px) algum dia se desalinhem.
        alinharRodape();
    }
    iniciar();

    function iniciarNavegacaoAbas() {
        var container = document.getElementById('container-abas-chrome');
        var btnEsquerda = document.getElementById('aba-nav-esquerda');
        var btnDireita = document.getElementById('aba-nav-direita');
        if (!container || !btnEsquerda || !btnDireita) {
            setTimeout(iniciarNavegacaoAbas, 300);
            return;
        }

        var MARGEM = 2;

        function atualizarSetas() {
            var temOverflow = container.scrollWidth > container.clientWidth + MARGEM;
            var podeVoltar = container.scrollLeft > MARGEM;
            var podeAvancar = container.scrollLeft < (container.scrollWidth - container.clientWidth - MARGEM);

            btnEsquerda.classList.toggle('visivel', temOverflow && podeVoltar);
            btnDireita.classList.toggle('visivel', temOverflow && podeAvancar);
        }

        function larguraDeUmaAba() {
            var primeiraAba = container.querySelector('.aba-chrome');
            return primeiraAba ? primeiraAba.getBoundingClientRect().width : 120;
        }

        btnEsquerda.addEventListener('click', function () {
            container.scrollBy({ left: -larguraDeUmaAba(), behavior: 'smooth' });
        });
        btnDireita.addEventListener('click', function () {
            container.scrollBy({ left: larguraDeUmaAba(), behavior: 'smooth' });
        });

        container.addEventListener('scroll', atualizarSetas);
        window.addEventListener('resize', atualizarSetas);

        new MutationObserver(atualizarSetas).observe(container, { childList: true });

        atualizarSetas();
    }
    iniciarNavegacaoAbas();

    function iniciarAlertaRodape() {
        // Delegação no 'document' (em vez de pegar o elemento e grudar o
        // listener nele) porque o conteúdo do badge/popup é reescrito pelo
        // Dash a cada callback (children/className mudam) — um listener
        // preso direto no nó corre risco de sumir junto se o Dash trocar o
        // nó por um novo. Delegar no document nunca perde o gancho.
        document.addEventListener('click', function (e) {
            var badge = e.target.closest && e.target.closest('#rodape-alerta-badge');
            var popup = document.getElementById('rodape-alerta-popup');
            if (!popup) return;

            if (badge) {
                popup.classList.toggle('aberta');
                e.stopPropagation();
                return;
            }

            // Clique fora do popup (e fora do badge, já tratado acima):
            // fecha se estiver aberto.
            if (popup.classList.contains('aberta') && !e.target.closest('#rodape-alerta-popup')) {
                popup.classList.remove('aberta');
            }
        });
    }
    iniciarAlertaRodape();

    function iniciarSeletorCor() {
        // Abre/fecha o painel flutuante ao clicar na caixinha — mesma
        // técnica de delegação de 'iniciarAlertaRodape' logo acima: o
        // card 'Curva' inteiro (com o seletor dentro) é recriado toda
        // vez que o usuário troca de aba ou reabre a edição, então um
        // listener preso direto no nó se perderia.
        document.addEventListener('click', function (e) {
            var caixa = e.target.closest && e.target.closest('.cor-picker-caixa');
            var painelAberto = document.querySelector('.cor-picker-painel.aberto');

            if (caixa) {
                var painel = caixa.parentElement.querySelector('.cor-picker-painel');
                var jaAberto = painel.classList.contains('aberto');
                if (painelAberto && painelAberto !== painel) painelAberto.classList.remove('aberto');
                painel.classList.toggle('aberto', !jaAberto);
                e.stopPropagation();
                return;
            }

            if (painelAberto && !e.target.closest('.cor-picker-painel')) {
                painelAberto.classList.remove('aberto');
            }
        });

        // Escreve um novo valor num dos 3 campos R/G/B disparando um
        // evento 'input' nativo — é assim que o Dash (que escuta o DOM,
        // não só cliques do React) percebe a mudança e roda
        // 'sincronizar_cor_rgb' em callbacks.py, sem precisar de nenhum
        // componente Dash "escondido" só pra fazer essa ponte.
        function definirCampoRgb(elemento, valor) {
            var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(elemento, valor);
            elemento.dispatchEvent(new Event('input', { bubbles: true }));
        }

        function aplicarRgb(wrapper, h, s, v) {
            // Busca os 3 campos pela ORDEM em que nascem dentro do wrapper
            // (R, G, B — ver _campo_rgb x3 em _seletor_cor, renderizadores.py),
            // não mais por id fixo: desde que _seletor_cor passou a aceitar
            // um 'prefixo' (pode existir mais de um seletor de cor no
            // painel, ex: cor da 'Curva' e cor de fundo em 'Outros'), os
            // ids de cada campo variam por instância — só a ORDEM é garantida.
            var rgb = window.wizzardCor.hsvParaRgb(h, s, v);
            wrapper.dataset.hue = h;
            wrapper.dataset.sat = s;
            wrapper.dataset.val = v;

            // '.cor-picker-input' é a DIV que embrulha o <input> de
            // verdade (+ os botões de stepper +/- que essa versão do
            // dash-core-components desenha em volta de todo
            // dcc.Input(type='number')) — setar '.value' diretamente
            // nessa DIV lança 'Illegal invocation' (não é um
            // HTMLInputElement) e aborta a função pela metade, silen-
            // ciosamente: o clique/arraste na área/matiz parava de
            // fazer efeito nenhum, mas digitar direto no campo
            // continuava funcionando (isso não passa por aqui, é
            // digitação nativa do navegador). Por isso o 'input' de
            // verdade, dentro dela.
            var campos = wrapper.querySelectorAll('.cor-picker-input input');
            if (campos[0]) definirCampoRgb(campos[0], rgb.r);
            if (campos[1]) definirCampoRgb(campos[1], rgb.g);
            if (campos[2]) definirCampoRgb(campos[2], rgb.b);
        }

        var arrastandoArea = null;
        var arrastandoHue = null;

        document.addEventListener('mousedown', function (e) {
            var area = e.target.closest && e.target.closest('.cor-picker-area');
            var hue = e.target.closest && e.target.closest('.cor-picker-hue');

            if (area) {
                arrastandoArea = area;
                moverNaArea(area, e);
                e.preventDefault();
            } else if (hue) {
                arrastandoHue = hue;
                moverNoHue(hue, e);
                e.preventDefault();
            }
        });

        document.addEventListener('mousemove', function (e) {
            if (arrastandoArea) moverNaArea(arrastandoArea, e);
            if (arrastandoHue) moverNoHue(arrastandoHue, e);
        });

        document.addEventListener('mouseup', function () {
            arrastandoArea = null;
            arrastandoHue = null;
        });

        // Área de saturação (eixo X) / brilho (eixo Y, invertido: topo =
        // brilho máximo). A matiz não muda aqui, só lê o 'data-hue' que
        // já está salvo no wrapper (escrito no primeiro render em Python
        // ou pelo último arraste na barra de matiz).
        function moverNaArea(area, e) {
            var wrapper = area.closest('.cor-picker-wrapper');
            if (!wrapper) return;
            var rect = area.getBoundingClientRect();
            var x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
            var y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
            var h = parseFloat(wrapper.dataset.hue || '0');
            aplicarRgb(wrapper, h, x, 1 - y);

            var cursor = area.querySelector('.cor-picker-area-cursor');
            if (cursor) {
                cursor.style.left = (x * 100) + '%';
                cursor.style.top = (y * 100) + '%';
            }
        }

        function moverNoHue(hue, e) {
            var wrapper = hue.closest('.cor-picker-wrapper');
            if (!wrapper) return;
            var rect = hue.getBoundingClientRect();
            var x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
            var h = x * 360;
            var s = parseFloat(wrapper.dataset.sat || '0');
            var v = parseFloat(wrapper.dataset.val || '0');
            aplicarRgb(wrapper, h, s, v);

            var fundo = wrapper.querySelector('.cor-picker-area-fundo');
            if (fundo) fundo.style.backgroundColor = 'hsl(' + h.toFixed(1) + ', 100%, 50%)';

            var cursor = hue.querySelector('.cor-picker-hue-cursor');
            if (cursor) cursor.style.left = (x * 100) + '%';
        }
    }
    iniciarSeletorCor();

    // Mapa de comandos LaTeX 'simples' -> símbolo Unicode equivalente,
    // usado nas caixas de texto de Título/Axis x/Axis y da seção
    // 'Eixos' (ver 'painel-edicao-latex-input' em edit_menu.css e
    // _linha_eixo em renderizadores.py). NÃO é um motor de LaTeX de
    // verdade (sem fórmulas, frações, sub/sobrescrito) — só troca o
    // comando digitado pelo caractere Unicode correspondente, porque
    // um <input> comum só mostra texto puro, nunca fórmula renderizada.
    // Lista ordenada com os nomes mais longos primeiro onde há risco de
    // sobreposição (ex: 'Sigma' antes de qualquer coisa que pudesse
    // bater como prefixo dela).
    var MAPA_LATEX_SIMPLES = [
        ['\\Delta', 'Δ'], ['\\delta', 'δ'],
        ['\\Gamma', 'Γ'], ['\\gamma', 'γ'],
        ['\\Theta', 'Θ'], ['\\theta', 'θ'],
        ['\\Lambda', 'Λ'], ['\\lambda', 'λ'],
        ['\\Sigma', 'Σ'], ['\\sigma', 'σ'],
        ['\\Omega', 'Ω'], ['\\omega', 'ω'],
        ['\\Phi', 'Φ'], ['\\phi', 'φ'],
        ['\\Psi', 'Ψ'], ['\\psi', 'ψ'],
        ['\\Pi', 'Π'], ['\\pi', 'π'],
        ['\\alpha', 'α'], ['\\beta', 'β'], ['\\chi', 'χ'],
        ['\\epsilon', 'ε'], ['\\eta', 'η'], ['\\mu', 'μ'],
        ['\\nu', 'ν'], ['\\xi', 'ξ'], ['\\rho', 'ρ'], ['\\tau', 'τ'],
        ['\\infty', '∞'], ['\\pm', '±'], ['\\mp', '∓'],
        ['\\times', '×'], ['\\div', '÷'], ['\\cdot', '·'],
        ['\\leq', '≤'], ['\\geq', '≥'], ['\\neq', '≠'], ['\\approx', '≈'],
        ['\\equiv', '≡'], ['\\rightarrow', '→'], ['\\leftarrow', '←'],
        ['\\sqrt', '√'], ['\\circ', '°'], ['\\degree', '°'],
        ['\\partial', '∂'], ['\\nabla', '∇'], ['\\sum', 'Σ'],
        ['\\prod', 'Π'], ['\\int', '∫'],
    ];

    function traduzirLatexSimples(texto) {
        var resultado = texto;
        MAPA_LATEX_SIMPLES.forEach(function (par) {
            resultado = resultado.split(par[0]).join(par[1]);
        });
        // '$...$' são só os delimitadores de 'modo matemático' do
        // LaTeX — depois que os comandos já viraram símbolo, não
        // sobra função nenhuma pra eles aqui (não existe renderização
        // de fórmula real nesta caixa, só a troca pontual de símbolo).
        resultado = resultado.split('$').join('');
        return resultado;
    }

    function iniciarTraducaoLatex() {
        // Setter nativo de 'value' do <input>: setar 'e.target.value'
        // direto funciona visualmente, mas o React (por trás do
        // dcc.Input) rastreia o valor anterior por fora do DOM e pode
        // não perceber a troca — resultando no campo "voltando" pro
        // texto digitado assim que o Dash re-renderiza algo. Usar o
        // setter nativo (em vez da atribuição direta) antes de disparar
        // o evento 'input' é o contorno padrão pra isso.
        var setterNativoValue = Object.getOwnPropertyDescriptor(
            window.HTMLInputElement.prototype, 'value'
        ).set;

        document.addEventListener('input', function (e) {
            var alvo = e.target;
            // 'painel-edicao-latex-input' foi passada como className do
            // dcc.Input, mas essa versão do dash-core-components desenha
            // um <input type='text'> DENTRO de uma <div> que leva a
            // className (mesma estrutura de '.cor-picker-input' — ver
            // iniciarSeletorCor logo acima, e de '.painel-edicao-
            // stepper-input' — ver alternar_stepper em callbacks.py) —
            // então o alvo real do evento 'input' (o <input>) nunca tem
            // essa classe; é preciso checar o PAI mais próximo com ela.
            var wrapper = alvo && alvo.closest && alvo.closest('.painel-edicao-latex-input');
            if (!wrapper || alvo.tagName !== 'INPUT') return;

            var original = alvo.value;
            var traduzido = traduzirLatexSimples(original);
            if (traduzido === original) return;

            setterNativoValue.call(alvo, traduzido);
            alvo.dispatchEvent(new Event('input', { bubbles: true }));

            // Cursor vai pro fim: a troca normalmente ENCURTA o texto
            // (ex: 6 caracteres '\Delta' viram 1 'Δ'), então preservar a
            // posição exata exigiria mapear cada substituição
            // individualmente. Pra caixas curtas de título/rótulo (uso
            // real daqui), ir pro fim é a opção simples e previsível.
            var posicao = traduzido.length;
            alvo.setSelectionRange(posicao, posicao);
        });
    }
    iniciarTraducaoLatex();

    function iniciarSelecaoCorte() {
        // Modo de seleção de 'Aparar dados' (e, no futuro, 'Excluir
        // dados' — mesma mecânica de 2 cliques).
        //
        // A guia vermelha TRACEJADA + o "tooltip" de valores (tempo +
        // valor de cada curva visível na posição do mouse) são 100%
        // NOSSOS agora — calculados na mão a partir da posição do
        // mouse (pixel -> dado, igual um eixo normal) e de
        // 'gd.data' diretamente, SEM depender do sistema de hover do
        // Plotly ('plotly_hover'/'plotly_click'). Isso já foi feito
        // de outro jeito antes (usando os eventos nativos do Plotly,
        // que ENCAIXAM no ponto de dado mais próximo) — funcionava,
        // mas os dois sistemas de hover rodando juntos (o nosso e o
        // do Plotly, mesmo com o visual dele escondido via CSS)
        // deixava a resposta visivelmente mais lenta. Calcular tudo
        // por conta própria, sem o Plotly processar hover nenhum por
        // trás, é mais direto e mais rápido.
        //
        // O gráfico só reage quando 'container-grafico' (o wrapper
        // ESTÁVEL — ver layout.py; dcc.Graph em si não reflete bem
        // atualizações de className via callback, peculiaridade da
        // própria biblioteca) tem a classe 'corte-ativo', ligada/
        // desligada por iniciar_selecao_corte/confirmar_corte/
        // cancelar_corte em callbacks.py. A guia PARA de seguir o
        // mouse (mas o tooltip de valores continua) assim que o
        // segundo corte é clicado — 'corte-completo' (adicionada por
        // registrar_clique_corte no mesmo momento que o segundo
        // clique é aceito) é o que marca esse ponto.

        function emModoSelecao() {
            var container = document.getElementById('container-grafico');
            return !!(container && container.classList.contains('corte-ativo'));
        }

        function selecaoCompleta() {
            var container = document.getElementById('container-grafico');
            return !!(container && container.classList.contains('corte-completo'));
        }

        // Shapes JÁ DESENHADAS pelo Python (linhas sólidas + hachura +
        // manípulo dos cortes confirmados) — filtra fora qualquer guia
        // tracejada de um hover anterior, senão cada novo movimento
        // empilharia mais uma linha em cima da última em vez de
        // substituir.
        function formasConfirmadas(gd) {
            return (gd.layout.shapes || []).filter(function (s) {
                return !(s.line && s.line.dash === 'dash');
            });
        }

        // Converte a posição do mouse (pixels, relativa à JANELA) pro
        // valor correspondente no eixo X dos DADOS — usa o range atual
        // do eixo (gd._fullLayout.xaxis.range, que o Plotly mantém
        // sincronizado mesmo depois de um zoom/pan manual) e a área de
        // plotagem em pixels (gd._fullLayout._size: margens l/r/t/b e
        // largura/altura úteis), não o tamanho do <svg> inteiro (que
        // inclui eixos, títulos, legenda).
        function pixelParaDadoX(gd, clientX) {
            // A referência de pixel é o próprio <svg> ('svg.main-svg'),
            // não o <div class="js-plotly-plot"> que o envolve — esse
            // div tem 'padding: 12px 12px 0 12px' (ver '.centro .js-
            // plotly-plot' em central_menu.css, intencional, pra dar
            // uma respiração visual ao redor do gráfico), então usar o
            // rect DELE como base jogava a guia ~12px pra DIREITA do
            // cursor de verdade (confirmado medindo: a linha desenhada
            // saía sistematicamente ~12px à direita da posição real do
            // mouse) — exatamente o "a barra parece estar à direita da
            // mira" relatado. O <svg> não tem esse padding — sua borda
            // esquerda já é o x=0 de verdade no sistema de coordenadas
            // que '_fullLayout._size' usa.
            var svg = gd.querySelector('svg.main-svg') || gd;
            var rect = svg.getBoundingClientRect();
            var tamanho = gd._fullLayout._size;
            var range = gd._fullLayout.xaxis.range;
            var fracao = (clientX - rect.left - tamanho.l) / tamanho.w;
            return range[0] + fracao * (range[1] - range[0]);
        }

        // Índice do valor em 'xs' mais PRÓXIMO de 'xAlvo' — busca
        // binária (xs vem sempre ordenado: é a coluna de tempo de uma
        // série temporal) pra não escanear o array inteiro (pode ter
        // até 8.000 pontos, ver MAX_PONTOS_EXIBICAO em plotter.py) a
        // cada movimento do mouse.
        function indiceMaisProximo(xs, xAlvo) {
            if (!xs || !xs.length) return null;
            var ini = 0, fim = xs.length - 1;
            if (xAlvo <= xs[ini]) return ini;
            if (xAlvo >= xs[fim]) return fim;
            while (fim - ini > 1) {
                var meio = (ini + fim) >> 1;
                if (xs[meio] < xAlvo) { ini = meio; } else { fim = meio; }
            }
            return (Math.abs(xs[ini] - xAlvo) <= Math.abs(xs[fim] - xAlvo)) ? ini : fim;
        }

        function formatarNumeroTooltip(v) {
            if (v === null || v === undefined || typeof v !== 'number' || isNaN(v)) return '—';
            var abs = Math.abs(v);
            var casas = abs >= 1000 ? 0 : (abs >= 10 ? 2 : 4);
            return v.toLocaleString('pt-BR', { minimumFractionDigits: casas, maximumFractionDigits: casas });
        }

        // O tooltip é um <div> nosso, fora do SVG do Plotly (não dá
        // pra desenhar texto arbitrário formatado como shape) — um só
        // elemento reaproveitado (criado na primeira vez que precisa,
        // só reposicionado/reescrito depois), preso no <body> com
        // 'position: fixed' pra não depender de nenhum ancestral
        // posicionado.
        function elementoTooltip() {
            var el = document.getElementById('corte-tooltip-custom');
            if (!el) {
                el = document.createElement('div');
                el.id = 'corte-tooltip-custom';
                el.className = 'corte-tooltip-custom';
                document.body.appendChild(el);
            }
            return el;
        }

        function atualizarTooltip(gd, xDado, clientX, clientY) {
            var el = elementoTooltip();
            var html = '<div class="corte-tooltip-x">' + formatarNumeroTooltip(xDado) + '</div>';
            // 'gd.data' guarda os traços como o Plotly recebeu (pode
            // vir com x/y CODIFICADOS num formato binário compacto —
            // {dtype, bdata} — pra series longas, confirmado
            // inspecionando o DOM real); 'gd._fullData' é a versão já
            // TOTALMENTE resolvida/decodificada que o Plotly usa pra
            // desenhar de verdade (array tipado de números soltos,
            // 'length' e indexação funcionam normal) — é essa que
            // precisa ser lida aqui, não 'gd.data'.
            (gd._fullData || []).forEach(function (traco) {
                var idx = indiceMaisProximo(traco.x, xDado);
                if (idx === null || !traco.y) return;
                var cor = (traco.line && traco.line.color) || '#333';
                var nome = traco.name || '';
                html += '<div class="corte-tooltip-serie">' +
                    '<span class="corte-tooltip-cor" style="background:' + cor + '"></span>' +
                    nome + ' : ' + formatarNumeroTooltip(traco.y[idx]) +
                    '</div>';
            });
            el.innerHTML = html;
            el.style.left = (clientX + 16) + 'px';
            el.style.top = (clientY - 12) + 'px';
            el.style.display = 'block';
        }

        function esconderTooltip() {
            var el = document.getElementById('corte-tooltip-custom');
            if (el) el.style.display = 'none';
        }

        // Liga/desliga o 'hovermode' de VERDADE do Plotly junto com o
        // modo de seleção — não é só esconder o visual dele via CSS
        // (o que já fazíamos antes): com 'hovermode: false' o Plotly
        // PARA de processar hover nenhum por trás, eliminando de vez o
        // trabalho duplicado que deixava as duas guias (a dele e a
        // nossa) competindo e a resposta mais lenta. Guarda o modo
        // ORIGINAL em 'dataset' pra devolver exatamente como estava
        // ao sair do modo de seleção (confirmar/cancelar).
        function sincronizarHovermode(gd) {
            if (!gd || !gd.layout) return;
            var container = document.getElementById('container-grafico');
            var ativo = !!(container && container.classList.contains('corte-ativo'));
            if (ativo && gd.layout.hovermode !== false) {
                gd.dataset.corteHovermodeOriginal = gd.layout.hovermode || 'x unified';
                Plotly.relayout(gd, { hovermode: false });
            } else if (!ativo && gd.layout.hovermode === false) {
                Plotly.relayout(gd, { hovermode: gd.dataset.corteHovermodeOriginal || 'x unified' });
                esconderTooltip();
            }
        }

        // Liga os listeners uma única vez por elemento de gráfico —
        // 'gd' muda de instância sempre que 'container-grafico.
        // children' é substituído por inteiro (ver confirmar_corte/
        // cancelar_corte, callbacks.py); o guard via 'dataset.
        // corteLigado' evita ligar os mesmos listeners duas vezes numa
        // instância que já os tem, e o 'mouseenter' (fase de captura,
        // que ele não faz bubble normalmente) garante que uma
        // instância NOVA seja pega assim que o mouse chega nela, sem
        // precisar de um MutationObserver à parte.
        document.addEventListener('mouseenter', function (e) {
            var wrapper = e.target.closest && e.target.closest('#grafico-plotly-real');
            if (!wrapper) return;
            var gd = wrapper.querySelector('.js-plotly-plot');
            if (!gd || gd.dataset.corteLigado) return;
            gd.dataset.corteLigado = '1';

            // Observa a classe de 'container-grafico' pra ligar/
            // desligar o hovermode no MOMENTO exato em que o modo de
            // seleção entra/sai — não dá pra fazer isso só no
            // 'mouseenter' (o mouse pode já estar em cima do gráfico
            // quando o usuário clica em 'aparar-dados').
            //
            // NÃO usa o 'gd' capturado aqui (do 'mouseenter' que
            // ligou este observer) dentro do callback — depois de
            // confirmar/cancelar, 'container-grafico.children' é
            // substituído por INTEIRO (novo dcc.Graph, novo 'gd'), e
            // esse 'gd' antigo fica órfão (removido do documento);
            // chamar 'sincronizarHovermode' nele de novo (o observer
            // continua vivo — só é criado uma vez, por causa do guard
            // 'corteObservado' logo abaixo) lia '.layout' de um gráfico
            // morto e quebrava com 'Cannot read properties of
            // undefined'. Busca o 'gd' ATUAL do DOM a cada disparo do
            // observer em vez de depender do fechamento.
            var alvoObservado = document.getElementById('container-grafico');
            if (alvoObservado && !alvoObservado.dataset.corteObservado) {
                alvoObservado.dataset.corteObservado = '1';
                new MutationObserver(function () {
                    var wrapperAtual = document.getElementById('grafico-plotly-real');
                    var gdAtual = wrapperAtual && wrapperAtual.querySelector('.js-plotly-plot');
                    if (gdAtual) sincronizarHovermode(gdAtual);
                }).observe(alvoObservado, { attributes: true, attributeFilter: ['class'] });
            }
            sincronizarHovermode(gd);

            gd.addEventListener('mousemove', function (e2) {
                if (!emModoSelecao()) return;
                var xDado = pixelParaDadoX(gd, e2.clientX);
                atualizarTooltip(gd, xDado, e2.clientX, e2.clientY);
                if (selecaoCompleta()) return;
                var formas = formasConfirmadas(gd);
                formas.push({
                    type: 'line', xref: 'x', yref: 'paper',
                    x0: xDado, x1: xDado, y0: 0, y1: 1,
                    line: { color: '#D62728', width: 2, dash: 'dash' },
                });
                Plotly.relayout(gd, { shapes: formas });
            });

            gd.addEventListener('mouseleave', function () {
                if (!emModoSelecao()) return;
                esconderTooltip();
                if (!selecaoCompleta()) {
                    Plotly.relayout(gd, { shapes: formasConfirmadas(gd) });
                }
            });

            // O clique de verdade não desenha nada aqui (isso é papel
            // do Python, depois que o valor for confirmado como um
            // corte — ver registrar_clique_corte em callbacks.py) — só
            // ESCREVE o valor no campo escondido 'corte-clique-x',
            // pelo mesmo truque de setter nativo + evento 'input' já
            // usado no seletor de cor (iniciarSeletorCor, acima) — é
            // isso que faz o Dash perceber a mudança e rodar o
            // callback Python correspondente.
            gd.addEventListener('click', function (e2) {
                if (!emModoSelecao() || selecaoCompleta()) return;
                var xDado = pixelParaDadoX(gd, e2.clientX);
                var campo = document.getElementById('corte-clique-x');
                if (!campo) return;
                var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                // O Dash só reage quando o valor MUDA: clicar exatamente
                // no mesmo X do último clique (ex: cancelar logo depois
                // de marcar o início e recomeçar no mesmo ponto) era
                // ignorado. Nesse caso limpa antes — registrar_clique_
                // corte ignora valor vazio (None) — e aí escreve.
                if (String(campo.value) === String(xDado)) {
                    setter.call(campo, '');
                    campo.dispatchEvent(new Event('input', { bubbles: true }));
                }
                setter.call(campo, xDado);
                campo.dispatchEvent(new Event('input', { bubbles: true }));
            });

            /* PAUSADO por enquanto: arraste dos manípulos das guias já
               confirmadas — ver o passo a passo completo pra retomar
               no comentário de aplicar_guias_corte, plotter.py (esse
               é o passo 4 da lista: descomentar o bloco inteiro
               abaixo). Já tinha ficado funcionando e testado em
               navegador real, mas a decisão foi adiar essa interação
               específica por enquanto ("a barra ainda não está
               100%"). Sem nenhum shape com editable=true no momento
               (ver plotter.py), 'plotly_relayout' nunca dispara com
               'shapes[4]'/'shapes[5]' de qualquer forma — comentado
               só por clareza, não por necessidade.

            gd.on('plotly_relayout', function (dadosEvento) {
                // Nenhuma checagem de 'corte-completo' aqui de propósito
                // — este handler só tem QUALQUER EFEITO em shapes com
                // 'editable: true' (ver _pilula_arraste, plotter.py), e
                // essas SÓ existem depois que os 2 cortes já foram
                // confirmados (arrastavel=True só é passado nesse
                // momento) — ou seja, um 'shapes[4].x0'/'shapes[5].x0'
                // aparecendo aqui já PROVA por construção que a seleção
                // está completa, sem precisar reconferir isso por fora.
                if (!emModoSelecao()) return;

                // Trava de reentrância: o PRÓPRIO 'Plotly.relayout' que
                // este handler chama lá embaixo (pra sincronizar linha +
                // hachura com o manípulo) também mexe em 'shapes[...]',
                // o que dispara um NOVO evento 'plotly_relayout' — sem
                // essa trava, esse eco reentra no mesmo handler, chama
                // relayout de novo, dispara outro eco, e por aí vai
                // (loop infinito de verdade — foi isso que travava o
                // navegador inteiro num arraste real, confirmado
                // testando: o gesto nunca terminava). Só o disparo
                // ORIGINAL (do arraste de verdade) processa; os ecos
                // causados por nós mesmos são ignorados.
                if (gd.dataset.corteSincronizandoArraste === '1') return;

                // Quem arrasta de verdade é o MANÍPULO (índice 4 ou 5
                // — ver docstring de aplicar_guias_corte, plotter.py),
                // não a linha em si (ver _linha_guia_corte pro motivo:
                // um manípulo 'acima' da linha sempre intercepta o
                // clique antes dela). Um arraste move o manípulo
                // INTEIRO (x0 E x1 mudam juntos, mantendo a largura),
                // então o CENTRO — não x0 sozinho — é o valor de
                // corte de verdade.
                var idxPilula = null, x0Novo = null, x1Novo = null;
                Object.keys(dadosEvento).forEach(function (chave) {
                    var m0 = chave.match(/^shapes\[(4|5)\]\.x0$/);
                    if (m0) { idxPilula = parseInt(m0[1], 10); x0Novo = dadosEvento[chave]; }
                    var m1 = chave.match(/^shapes\[(4|5)\]\.x1$/);
                    if (m1) { x1Novo = dadosEvento[chave]; }
                });
                if (idxPilula === null || x0Novo === null || x1Novo === null) return;

                var novoX = (x0Novo + x1Novo) / 2;
                var meiaLarguraPilula = (x1Novo - x0Novo) / 2;
                var idxLinha = idxPilula === 4 ? 1 : 3;
                var idxRetangulo = idxPilula === 4 ? 0 : 2;
                var idxLinhaIrma = idxPilula === 4 ? 3 : 1;
                var xIrma = gd.layout.shapes[idxLinhaIrma].x0;

                // Não deixa um corte passar do outro (a região 'entre
                // os dois' deixaria de fazer sentido) — se passou,
                // volta pra bem perto da linha irmã (uma fração
                // minúscula do range visível do eixo, nunca um valor
                // fixo em unidades de dado, que poderia ser enorme ou
                // minúsculo dependendo da escala).
                var range = gd._fullLayout.xaxis.range;
                var margemSegura = Math.abs(range[1] - range[0]) * 0.003;
                var invadiu = (idxPilula === 4 && novoX >= xIrma) || (idxPilula === 5 && novoX <= xIrma);
                if (invadiu) {
                    novoX = idxPilula === 4 ? (xIrma - margemSegura) : (xIrma + margemSegura);
                }

                // Um ÚNICO Plotly.relayout sincroniza os 3: o próprio
                // manípulo (volta pro centro corrigido, se invadiu — ou
                // fica exatamente onde já estava, se não), a LINHA
                // (segue o manípulo — é ela quem representa o corte de
                // verdade pro resto da interface) e a hachura vizinha.
                var ajuste = {};
                ajuste['shapes[' + idxLinha + '].x0'] = novoX;
                ajuste['shapes[' + idxLinha + '].x1'] = novoX;
                ajuste['shapes[' + idxRetangulo + '].' + (idxPilula === 4 ? 'x1' : 'x0')] = novoX;
                ajuste['shapes[' + idxPilula + '].x0'] = novoX - meiaLarguraPilula;
                ajuste['shapes[' + idxPilula + '].x1'] = novoX + meiaLarguraPilula;

                gd.dataset.corteSincronizandoArraste = '1';
                Plotly.relayout(gd, ajuste).then(function () {
                    gd.dataset.corteSincronizandoArraste = '';
                });

                // Informa o Python (mesmo truque de sempre) — ele grava
                // o novo valor em 'corte-selecao-store' e redesenha a
                // figura oficial (arrastar_corte, callbacks.py); até
                // essa resposta chegar, o que o usuário já vê na tela
                // (linha + hachura + manípulo) está correto de
                // qualquer forma.
                var campo = document.getElementById(idxPilula === 4 ? 'corte-arraste-primeiro' : 'corte-arraste-segundo');
                if (!campo) return;
                var setterArraste = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                setterArraste.call(campo, novoX);
                campo.dispatchEvent(new Event('input', { bubbles: true }));
            });
            */
        }, true);
    }
    iniciarSelecaoCorte();

    function iniciarEscCancelaCorte() {
        // Esc cancela um corte em andamento ('Aparar'/'Excluir dados'),
        // em qualquer fase — mesma ponte JS -> Dash do clique no
        // gráfico: incrementa o campo escondido 'corte-tecla-esc' e
        // cancelar_corte (src/callbacks/corte.py) faz o resto. Só age
        // com 'corte-ativo' em '#container-grafico' (mesma classe que
        // liga iniciarSelecaoCorte), então Esc fora do corte não faz
        // nada.
        document.addEventListener('keydown', function (e) {
            if (e.key !== 'Escape') return;
            var grafico = document.getElementById('container-grafico');
            if (!grafico || !grafico.classList.contains('corte-ativo')) return;
            var campo = document.getElementById('corte-tecla-esc');
            if (!campo) return;
            var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(campo, (parseInt(campo.value, 10) || 0) + 1);
            campo.dispatchEvent(new Event('input', { bubbles: true }));
            e.preventDefault();
        });
    }
    iniciarEscCancelaCorte();

    function iniciarBarraCarregamentoRodape() {
        // Liga o preenchimento verde do '#rodape-status' ao estado REAL de
        // carregamento do Dash: o dcc.Loading que envolve 'container-grafico'
        // (ver layout.py, id='loading-grafico') marca esse elemento com o
        // atributo 'data-dash-is-loading="true"' enquanto um callback que o
        // atualiza está rodando (ex: upload de arquivo) — não precisamos de
        // nenhum Output/State novo no Python, só observar esse atributo.
        function tentar() {
            var alvo = document.getElementById('container-grafico');
            // Barra ocupa a seção central inteira do rodapé (não só o texto
            // da mensagem do mago) — ver '.rodape-progresso-central' em
            // status_menu.css e o motivo no comentário logo acima.
            var barra = document.getElementById('rodape-progresso-central');
            if (!alvo || !barra) {
                setTimeout(tentar, 300);
                return;
            }

            var progresso = 0;
            var intervalo = null;
            var estavaCarregando = false;

            function definirLargura(pct) {
                barra.style.width = pct + '%';
            }

            function iniciarProgresso() {
                clearInterval(intervalo);
                barra.classList.remove('rodape-concluido');
                barra.classList.add('rodape-carregando');
                progresso = 0;
                definirLargura(0);

                // Cresce rápido no início e desacelera perto de 90% —
                // como não dá pra saber a duração real do processamento
                // (é um callback síncrono do Dash), a barra só "assume"
                // os últimos 10% quando o carregamento termina de fato
                // (ver concluirProgresso), em vez de fingir 100% antes da
                // hora.
                intervalo = setInterval(function () {
                    var passo = (90 - progresso) * 0.08;
                    progresso = Math.min(90, progresso + Math.max(passo, 0.4));
                    definirLargura(progresso);
                }, 120);
            }

            function concluirProgresso() {
                clearInterval(intervalo);
                barra.classList.remove('rodape-carregando');
                definirLargura(100);
                barra.classList.add('rodape-concluido');

                // A classe 'rodape-concluido' dispara a animação CSS
                // 'rodape-progresso-concluir' (0.7s): a barra fica cheia e
                // some por transparência, sem encolher de volta. Só depois
                // que a animação termina é que resetamos a largura pra 0 —
                // nesse ponto já está com opacity 0, então o reset não
                // aparece. A mensagem do mago (texto do '#rodape-status')
                // nunca é tocada aqui, só essa camada de preenchimento.
                setTimeout(function () {
                    barra.classList.remove('rodape-concluido');
                    definirLargura(0);
                }, 700);
            }

            new MutationObserver(function () {
                var carregando = alvo.getAttribute('data-dash-is-loading') === 'true';
                if (carregando && !estavaCarregando) {
                    iniciarProgresso();
                } else if (!carregando && estavaCarregando) {
                    concluirProgresso();
                }
                estavaCarregando = carregando;
            }).observe(alvo, { attributes: true, attributeFilter: ['data-dash-is-loading'] });
        }
        tentar();
    }
    iniciarBarraCarregamentoRodape();

    function iniciarBarraCarregamentoToolbar(idPrompt, idBarra) {
        // Serve aos dois prompts da toolbar: o 'Confirmar seleção?' do
        // Aparar/Excluir e o aviso do mago no Merge (mesmo surgimento).
        // MESMO padrão VISUAL da barra do rodapé (iniciarBarraCarregamentoRodape,
        // logo acima — reaproveita literalmente as classes 'rodape-
        // carregando'/'rodape-concluido' e a keyframe 'rodape-progresso-
        // concluir'), mas o GATILHO é diferente por pedido explícito:
        // ANTES essa barra reagia ao 'data-dash-is-loading' de
        // 'container-grafico' (mesmo sinal do rodapé) — só que o
        // callback que desenha a guia do 2º clique
        // (registrar_clique_corte, callbacks.py) processa tão rápido
        // que, na prática, esse atributo virava true/false quase no
        // mesmo instante em que o prompt passava de 'display:none' pra
        // 'display:flex' (registrar_clique_corte muda os dois no MESMO
        // callback), então o observer quase nunca pegava as duas
        // condições ao mesmo tempo — a barra praticamente nunca
        // aparecia no momento certo, e o que se via (ou nem isso) era
        // só o reflexo do carregamento do clique de CONFIRMAR/CANCELAR,
        // que é um momento tardio demais.
        //
        // AGORA a barra observa o PRÓPRIO 'style.display' do prompt
        // ('#toolbar-confirmacao-corte', alternado por
        // iniciar_selecao_corte/registrar_clique_corte/confirmar_corte/
        // cancelar_corte em callbacks.py) — dispara exatamente quando o
        // prompt passa a existir na tela (o 2º clique, tanto em
        // 'Aparar dados' quanto em 'Excluir dados'), não quando um
        // callback específico termina de processar. E o grupo
        // mago/texto/botões ('.toolbar-confirmacao-conteudo', ver
        // layout.py/icon_menu.css) fica com opacity:0 enquanto a barra
        // "carrega" — só é revelado DEPOIS dela terminar, de propósito:
        // a barra puxa o olhar do usuário pra cima ANTES dele ler a
        // pergunta, não ao mesmo tempo.
        function tentar() {
            var prompt = document.getElementById(idPrompt);
            var barra = document.getElementById(idBarra);
            var conteudo = prompt && prompt.querySelector('.toolbar-confirmacao-conteudo');
            if (!prompt || !barra || !conteudo) {
                setTimeout(tentar, 300);
                return;
            }

            var intervalo = null;
            var promptEstavaVisivel = false;

            // Duração fixa da "carga" antes de revelar mago/texto/
            // botões — não depende mais de nenhum callback do Dash (ver
            // comentário acima), então um valor fixo é suficiente: só
            // precisa dar tempo do olho notar o brilho crescendo antes
            // do texto/botões aparecerem.
            var DURACAO_CARGA_MS = 500;

            function promptVisivel() {
                return prompt.style.display !== 'none';
            }

            function definirLargura(pct) {
                barra.style.width = pct + '%';
            }

            function tocarBarra() {
                clearInterval(intervalo);
                barra.classList.remove('rodape-concluido');
                barra.classList.add('rodape-carregando');
                conteudo.classList.add('toolbar-confirmacao-conteudo-escondido');
                definirLargura(0);

                var inicio = Date.now();
                intervalo = setInterval(function () {
                    var decorrido = Date.now() - inicio;
                    definirLargura(Math.min(100, (decorrido / DURACAO_CARGA_MS) * 100));
                    if (decorrido >= DURACAO_CARGA_MS) {
                        clearInterval(intervalo);
                        barra.classList.remove('rodape-carregando');
                        barra.classList.add('rodape-concluido');
                        conteudo.classList.remove('toolbar-confirmacao-conteudo-escondido');
                        // Mesmo padrão do rodapé: a barra fica cheia e
                        // some por transparência (keyframe
                        // 'rodape-progresso-concluir'), nunca encolhendo
                        // de volta — só depois que a animação termina é
                        // que a largura é resetada pra 0 (já com
                        // opacity 0, então o reset não aparece).
                        setTimeout(function () {
                            barra.classList.remove('rodape-concluido');
                            definirLargura(0);
                        }, 700);
                    }
                }, 30);
            }

            function resetar() {
                // Prompt sumiu (confirmou/cancelou) antes da barra
                // terminar de "carregar" (seleção bem rápida) — limpa
                // tudo sem deixar a barra/observação presa num estado
                // parcial, pronta pra tocar do zero na próxima seleção.
                clearInterval(intervalo);
                barra.classList.remove('rodape-carregando', 'rodape-concluido');
                definirLargura(0);
                conteudo.classList.remove('toolbar-confirmacao-conteudo-escondido');
            }

            new MutationObserver(function () {
                var visivel = promptVisivel();
                if (visivel && !promptEstavaVisivel) {
                    tocarBarra();
                } else if (!visivel && promptEstavaVisivel) {
                    resetar();
                }
                promptEstavaVisivel = visivel;
            }).observe(prompt, { attributes: true, attributeFilter: ['style'] });
        }
        tentar();
    }
    iniciarBarraCarregamentoToolbar('toolbar-confirmacao-corte', 'toolbar-confirmacao-progresso');
    iniciarBarraCarregamentoToolbar('toolbar-pergunta-fundir', 'toolbar-pergunta-fundir-progresso');
});
</script>
"""


# No <head>, antes dos scripts do Dash: todo pedido do app leva o projeto da
# página (src/gui/sessoes.py), e a resposta diz se algo foi salvo.
SCRIPT_PROJETO = r"""
<script>
(function () {
    var original = window.fetch;
    // Voltar (botão do navegador) para a tela de projetos: o navegador pode
    // mostrar a página guardada, com a lista antiga.
    // Esc fecha a imagem aberta por cima da tela.
    document.addEventListener('keydown', function (evento) {
        var aberto = document.getElementById('visualizador-imagem');
        if (evento.key === 'Escape' && aberto && aberto.style.display !== 'none') {
            document.getElementById('visualizador-fechar').click();
        }
    });
    document.addEventListener('focusin', function (evento) {
        if (evento.target.matches && evento.target.matches('.arvore-item input')) evento.target.select();
    });
    window.addEventListener('pageshow', function (evento) {
        if (evento.persisted && location.pathname === '/') location.reload();
    });
    function mostrarSalvo(resposta) {
        if (resposta.headers.get('X-Arvore') && window.dash_clientside && window.dash_clientside.set_props) {
            window.dash_clientside.set_props('arvore-versao-store', {data: Date.now()});
        }
        // Desfazer/Refazer apagados quando a aba ativa não tem passo.
        var passos = resposta.headers.get('X-Desfazer');
        if (passos && window.dash_clientside && window.dash_clientside.set_props) {
            var n = passos.split(',');
            [['menu-desfazer', n[0]], ['menu-refazer', n[1]]].forEach(function (par) {
                var botao = document.getElementById(par[0]);
                var apagar = !(parseInt(par[1], 10) > 0);
                if (botao && botao.disabled !== apagar) window.dash_clientside.set_props(par[0], {disabled: apagar});
            });
        }
        var salvo = resposta.headers.get('X-Salvo');
        var alvo = document.getElementById('menubar-salvo');
        if (!alvo) return;
        if (resposta.status === 404) {
            alvo.textContent = '⚠ Este projeto não existe mais';
            alvo.className = 'menubar-salvo erro';
        } else if (!salvo) {
            return;
        } else if (salvo === 'erro') {
            alvo.textContent = '⚠ Não foi possível salvar';
            alvo.className = 'menubar-salvo erro';
        } else {
            alvo.textContent = '✓ Salvo às ' + new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
            alvo.className = 'menubar-salvo';
        }
    }
    window.fetch = function (endereco, opcoes) {
        var projeto = location.pathname.match(/^\/projeto\/([^\/]+)/);
        var caminho = typeof endereco === 'string' ? endereco : '';
        if (!projeto || caminho.indexOf('/_dash') !== 0) return original.call(this, endereco, opcoes);
        opcoes = Object.assign({}, opcoes);
        opcoes.headers = new Headers(opcoes.headers || {});
        opcoes.headers.set('X-Projeto', projeto[1]);
        return original.call(this, endereco, opcoes).then(function (resposta) {
            mostrarSalvo(resposta);
            return resposta;
        });
    };
})();
</script>
"""


def construir_index_string():
    """
    Monta o HTML raiz customizado do Dash, injetando SCRIPT_DIVISORIA no fim
    do <body>. As chaves duplas ({{%...%}}) são placeholders que o próprio
    Dash substitui depois — não mexer nelas.
    """
    return f"""
<!DOCTYPE html>
<html>
    <head>
        {SCRIPT_PROJETO}
        {{%metas%}}
        <title>{{%title%}}</title>
        {{%favicon%}}
        {{%css%}}
    </head>
    <body>
        {{%app_entry%}}
        <footer>
            {{%config%}}
            {{%scripts%}}
            {{%renderer%}}
        </footer>
        {SCRIPT_DIVISORIA}
    </body>
</html>
"""
