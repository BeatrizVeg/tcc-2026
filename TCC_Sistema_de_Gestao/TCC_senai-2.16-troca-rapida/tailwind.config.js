/** Config do Tailwind usado para gerar o CSS estático do painel do
 *  docente (assets/css/tailwind.compilado.css).
 *
 *  O painel do admin já usa um CSS compilado (admin.compilado.css); o
 *  painel do docente usava o compilador do Tailwind (vendor/tailwind.js,
 *  ~444 KB) carregado e executado em CADA troca de página — era o
 *  principal motivo da lentidão. Gere o CSS novamente depois de mudar
 *  classes no HTML/JS:
 *
 *      npx --yes tailwindcss@3.4.16 -c tailwind.config.js \
 *          -o assets/css/tailwind.compilado.css --minify
 */
module.exports = {
  content: [
    "./index.html",
    "./pages/*.html",
    "./assets/js/**/*.js",
    // O admin tem o próprio CSS compilado: não entra aqui.
    "!./pages/admin.html",
    "!./pages/admin_login.html",
    "!./assets/js/admin.js",
    "!./assets/js/admin_api.js",
    "!./assets/js/admin_login.js"
  ],
  theme: { extend: {} },
  plugins: []
};
