import { apiFetch, escapeHtml, showToast } from "../api.js?v=20261212tenant1";
import { WinMsg } from "../ui_patterns.js?v=20261212padroes3";

const ROLE_PRESETS = {
  operador: ["pdv", "caixa"],
  vendedor: ["pdv", "products"],
  gerente: ["dashboard", "pdv", "caixa", "products", "sales", "reports", "accounting"],
  contabil: ["dashboard", "products", "sales", "reports", "accounting", "settings"],
};

export async function renderControl(container, currentUser) {
  container.innerHTML = `<div class="card">Carregando controle de usuários e permissões...</div>`;

  let users = [];
  let modules = [];

  async function loadUsers() {
    const data = await apiFetch("/api/users");
    users = (data.users || []).filter((user) => currentUser?.username === "master" || user.username !== "master");
    modules = data.modules || [];
  }

  function openUserModal(existingUser = null) {
    const isEdit = Boolean(existingUser);
    const isRootMaster = existingUser?.username === "master";
    const isDemoMaster = isRootMaster && window.__MODAFISCAL_DEMO__;
    let draftPerms = new Set(existingUser ? existingUser.permissions : ROLE_PRESETS.operador);
    let selectedRole = existingUser ? existingUser.role : "operador";

    const modalRoot = document.getElementById("modal-root");

    const drawModal = () => {
      modalRoot.innerHTML = `
        <div class="modal-backdrop" id="usr-backdrop">
          <div class="modal-box" style="max-width:680px;max-height:88vh;display:flex;flex-direction:column;overflow:hidden;">
            <div class="modal-head" style="flex-shrink:0;">
              <strong>${isEdit ? `Editar Usuário: ${escapeHtml(existingUser.username)}` : "Cadastrar Novo Usuário"}</strong>
              <div style="display:flex;gap:8px;align-items:center;">
                <button type="submit" form="usr-form" class="btn btn-primary btn-sm" id="usr-save-top">Salvar</button>
                <button type="button" class="btn btn-outline btn-sm" id="usr-close">Fechar</button>
              </div>
            </div>
            <form id="usr-form" style="display:flex;flex-direction:column;flex:1;min-height:0;overflow:hidden;">
              <div class="modal-body" style="flex:1;min-height:0;overflow-y:auto;">
                <div class="grid-2">
                  <div class="form-group">
                    <label for="u-username">Usuário (Login) *</label>
                    <input id="u-username" class="mono" type="text" value="${escapeHtml(existingUser?.username || "")}" ${isEdit ? "disabled" : ""} placeholder="Ex.: maria.caixa" required />
                  </div>
                  <div class="form-group">
                    <label for="u-fullname">Nome Completo *</label>
                    <input id="u-fullname" type="text" value="${escapeHtml(existingUser?.full_name || "")}" placeholder="Ex.: Maria Oliveira" required />
                  </div>
                </div>

                <div class="grid-3">
                  <div class="form-group">
                    <label for="u-role">Perfil / Função</label>
                    <select id="u-role" ${isRootMaster ? "disabled" : ""}>
                      <option value="operador" ${selectedRole === "operador" ? "selected" : ""}>Operador (PDV / Caixa)</option>
                      <option value="vendedor" ${selectedRole === "vendedor" ? "selected" : ""}>Vendedor</option>
                      <option value="gerente" ${selectedRole === "gerente" ? "selected" : ""}>Gerente</option>
                      <option value="contabil" ${selectedRole === "contabil" ? "selected" : ""}>Contábil / Fiscal</option>
                      ${isRootMaster ? '<option value="master" selected>Master (Administrador / Desenvolvedor)</option>' : ""}
                    </select>
                  </div>
                  <div class="form-group">
                    <label for="u-pass">${isDemoMaster ? "Senha fixa da demonstração" : isEdit ? "Nova Senha (vazio = manter)" : "Senha de Acesso *"}</label>
                    <div style="display:flex;gap:6px;">
                      <input id="u-pass" type="password" ${isEdit ? "" : "required"} ${isDemoMaster ? "disabled" : ""} minlength="4" placeholder="${isDemoMaster ? "Demo@2026" : "Mín. 4 caracteres"}" />
                      <button type="button" id="u-toggle-pass" class="btn btn-outline btn-sm" ${isDemoMaster ? "disabled" : ""} title="Exibir ou ocultar senha" style="white-space:nowrap;">
                        Exibir
                      </button>
                    </div>
                  </div>
                  <div class="form-group" style="justify-content:center;">
                    <label style="display:flex;align-items:center;gap:8px;margin-top:18px;cursor:pointer;">
                      <input id="u-active" type="checkbox" ${existingUser ? (existingUser.active ? "checked" : "") : "checked"} ${isRootMaster ? "disabled" : ""} style="width:auto;" />
                      Usuário Ativo
                    </label>
                  </div>
                </div>

                <div style="border-top:1px solid var(--border);padding-top:14px;margin-top:6px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
                    <strong>Permissões de Acesso aos Módulos</strong>
                    ${
                      !isRootMaster
                        ? `<button type="button" class="btn btn-outline btn-sm" id="u-apply-preset">Aplicar Padrão do Perfil</button>`
                        : `<span class="badge badge-primary">Master possui acesso irrestrito</span>`
                    }
                  </div>
                  <div class="grid-2" style="gap:8px;">
                    ${modules
                      .map(
                        (m) => `
                      <label style="display:flex;align-items:flex-start;gap:9px;padding:10px;border:1px solid var(--border);border-radius:8px;cursor:pointer;background:var(--surface-alt);">
                        <input type="checkbox" class="u-perm-chk" value="${m.id}"
                          ${isRootMaster || draftPerms.has(m.id) ? "checked" : ""}
                          ${isRootMaster ? "disabled" : ""}
                          style="width:17px;height:17px;margin-top:2px;" />
                        <div>
                          <div style="font-weight:700;font-size:13px;">${escapeHtml(m.label)}</div>
                          <div class="form-hint">${escapeHtml(m.description)}</div>
                        </div>
                      </label>`
                      )
                      .join("")}
                  </div>
                </div>
              </div>
              <div class="modal-foot" style="flex-shrink:0;">
                <button type="button" class="btn btn-outline" id="usr-cancel">Cancelar</button>
                <button type="submit" class="btn btn-primary" id="usr-save">
                  ${isEdit ? "Salvar Alterações" : "Salvar"}
                </button>
              </div>
            </form>
          </div>
        </div>
      `;

      const close = () => (modalRoot.innerHTML = "");
      modalRoot.querySelector("#usr-close").addEventListener("click", close);
      modalRoot.querySelector("#usr-cancel").addEventListener("click", close);
      modalRoot.querySelector("#usr-backdrop").addEventListener("click", (e) => {
        if (e.target.id === "usr-backdrop") close();
      });

      const passInput = modalRoot.querySelector("#u-pass");
      const togglePassBtn = modalRoot.querySelector("#u-toggle-pass");
      togglePassBtn.addEventListener("click", () => {
        const show = passInput.type === "password";
        passInput.type = show ? "text" : "password";
        togglePassBtn.textContent = show ? "Ocultar" : "Exibir";
      });

      modalRoot.querySelector("#u-role")?.addEventListener("change", (e) => {
        selectedRole = e.target.value;
        if (!isEdit) {
          draftPerms = new Set(ROLE_PRESETS[selectedRole] || ["pdv"]);
          modalRoot.querySelectorAll(".u-perm-chk").forEach((c) => {
            c.checked = draftPerms.has(c.value);
          });
        }
      });

      modalRoot.querySelector("#u-apply-preset")?.addEventListener("click", () => {
        draftPerms = new Set(ROLE_PRESETS[selectedRole] || ["pdv"]);
        modalRoot.querySelectorAll(".u-perm-chk").forEach((c) => {
          c.checked = draftPerms.has(c.value);
        });
      });

      modalRoot.querySelectorAll(".u-perm-chk").forEach((c) =>
        c.addEventListener("change", () => {
          if (c.checked) draftPerms.add(c.value);
          else draftPerms.delete(c.value);
        })
      );

      modalRoot.querySelector("#usr-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const perms = Array.from(draftPerms);
        if (!isRootMaster && perms.length === 0) {
          showToast("Selecione pelo menos 1 módulo para o usuário acessar.", "error");
          return;
        }
        const saveBtn = modalRoot.querySelector("#usr-save");
        saveBtn.disabled = true;

        try {
          if (isEdit) {
            await apiFetch(`/api/users/${existingUser.id}`, {
              method: "PUT",
              body: JSON.stringify({
                full_name: modalRoot.querySelector("#u-fullname").value.trim(),
                role: selectedRole,
                password: modalRoot.querySelector("#u-pass").value,
                active: modalRoot.querySelector("#u-active").checked,
                permissions: perms,
              }),
            });
            showToast("Usuário e permissões atualizados!", "success");
          } else {
            await apiFetch("/api/users", {
              method: "POST",
              body: JSON.stringify({
                username: modalRoot.querySelector("#u-username").value.trim().toLowerCase(),
                full_name: modalRoot.querySelector("#u-fullname").value.trim(),
                role: selectedRole,
                password: modalRoot.querySelector("#u-pass").value,
                active: modalRoot.querySelector("#u-active").checked,
                permissions: perms,
              }),
            });
            showToast("Usuário cadastrado com sucesso!", "success");
          }
          close();
          await loadUsers();
          draw();
        } catch (err) {
          showToast(err.message, "error");
          saveBtn.disabled = false;
        }
      });
    };

    drawModal();
  }

  function draw() {
    const modLabelMap = Object.fromEntries(modules.map((m) => [m.id, m.label]));

    container.innerHTML = `
      <div class="card" style="margin-bottom:18px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div>
          <h2 style="margin:0;font-size:18px;font-weight:800;">Controle de Usuários &amp; Permissões de Acesso</h2>
          <div class="form-hint" style="margin-top:3px;">
            Cadastre operadores, vendedores e contadores definindo senha e quais módulos do sistema cada um pode acessar.
          </div>
        </div>
        <button id="ctrl-new-user-btn" type="button" class="btn btn-primary">+ Cadastrar Usuário</button>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Login / Nome</th>
                <th>Perfil</th>
                <th>Módulos Permitidos</th>
                <th>Status</th>
                <th>Ações</th>
              </tr>
            </thead>
            <tbody>
              ${users
                .map(
                  (u) => `
                <tr>
                  <td>
                    <div class="mono" style="font-weight:700;color:var(--primary);">${escapeHtml(u.username)}</div>
                    <div style="font-weight:600;">${escapeHtml(u.full_name)}</div>
                  </td>
                  <td><span class="badge badge-info">${escapeHtml(u.role)}</span></td>
                  <td>
                    <div style="display:flex;gap:5px;flex-wrap:wrap;">
                      ${(u.permissions || [])
                        .map((p) => `<span class="badge badge-neutral">${escapeHtml(modLabelMap[p] || p)}</span>`)
                        .join("")}
                    </div>
                  </td>
                  <td>
                    <span class="badge ${u.active ? "badge-success" : "badge-danger"}">
                      ${u.active ? "Ativo" : "Inativo"}
                    </span>
                  </td>
                  <td>
                    <div style="display:flex;gap:6px;">
                      <button type="button" class="btn btn-outline btn-sm ctrl-edit" data-id="${u.id}">Editar / Permissões</button>
                      ${
                        u.username !== "master" && u.active
                          ? `<button type="button" class="btn btn-outline btn-sm ctrl-del" data-id="${u.id}" style="color:var(--danger);">Desativar</button>`
                          : ""
                      }
                    </div>
                  </td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelector("#ctrl-new-user-btn").addEventListener("click", () => openUserModal(null));
    container.querySelectorAll(".ctrl-edit").forEach((b) =>
      b.addEventListener("click", () => {
        const found = users.find((u) => u.id === Number(b.dataset.id));
        if (found) openUserModal(found);
      })
    );
    container.querySelectorAll(".ctrl-del").forEach((b) =>
      b.addEventListener("click", async () => {
        if (!(await WinMsg.confirm("Deseja desativar este usuário?", { title: "Desativar Usuário" }))) return;
        try {
          const res = await apiFetch(`/api/users/${b.dataset.id}`, { method: "DELETE" });
          showToast(res.message, "success");
          await loadUsers();
          draw();
        } catch (err) {
          showToast(err.message, "error");
        }
      })
    );
  }

  try {
    await loadUsers();
    draw();
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar controle: ${escapeHtml(err.message)}</div>`;
  }
}
