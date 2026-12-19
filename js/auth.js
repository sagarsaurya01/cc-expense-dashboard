// Login gate. init() runs only after a confirmed Supabase session.
function buildLoginOverlay(){
  const o = document.createElement('div');
  o.id = 'loginOverlay';
  o.innerHTML = `
    <div class="loginCard">
      <div class="loginLogo">₹</div>
      <h2>Card Expense</h2>
      <p>Sorting workstation — sign in to continue.</p>
      <form id="loginForm">
        <input type="email" id="loginEmail" placeholder="Email" autocomplete="username" required>
        <input type="password" id="loginPass" placeholder="Password" autocomplete="current-password" required>
        <button type="submit" id="loginBtn">Sign in</button>
        <div class="loginErr" id="loginErr"></div>
      </form>
    </div>`;
  document.body.appendChild(o);
  return o;
}

function mountLogout(){
  const foot = document.querySelector('.rail .foot');
  if (!foot || document.getElementById('logoutBtn')) return;
  sb.auth.getUser().then(({data})=>{
    const email = data && data.user ? data.user.email : '';
    foot.innerHTML = `<span id="whoami" title="${email}">${email}</span>
      <button id="logoutBtn">Sign out</button>`;
    document.getElementById('logoutBtn').onclick = async ()=>{
      await sb.auth.signOut();
      location.reload();
    };
  });
}

// Resolves once there is a valid session (shows the login form if needed).
function requireAuth(){
  return new Promise(async (resolve)=>{
    const { data:{ session } } = await sb.auth.getSession();
    if (session){ mountLogout(); return resolve(); }

    const overlay = buildLoginOverlay();
    const form = document.getElementById('loginForm');
    const err  = document.getElementById('loginErr');
    form.onsubmit = async (e)=>{
      e.preventDefault();
      const btn = document.getElementById('loginBtn');
      err.textContent = ''; btn.disabled = true; btn.textContent = 'Signing in…';
      const email = document.getElementById('loginEmail').value.trim();
      const password = document.getElementById('loginPass').value;
      const { error } = await sb.auth.signInWithPassword({ email, password });
      if (error){
        err.textContent = error.message || 'Sign-in failed';
        btn.disabled = false; btn.textContent = 'Sign in';
        return;
      }
      overlay.remove();
      mountLogout();
      resolve();
    };
  });
}
