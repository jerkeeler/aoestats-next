<script lang="ts">
  import '../../app.css';
  import { page } from '$app/state';
  let { children } = $props();
</script>

<header>
  <div class="wrap">
    <a class="brand" href="/admin/patches">
      <img src="/favicon.png" width="32" height="32" alt="" />aoestats
    </a>
    <nav aria-label="Administration">
      <a href="/admin/patches" aria-current={page.url.pathname === '/admin/patches' ? 'page' : undefined}>
        Patches
      </a>
      <a href="/admin/changelog" aria-current={page.url.pathname === '/admin/changelog' ? 'page' : undefined}>
        Changelog
      </a>
    </nav>
    <form method="post" action="/admin/logout"><button>Sign out</button></form>
  </div>
</header>
{@render children()}

<style>
  header .wrap {
    max-width: 820px;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 22px;
  }
  form {
    margin-left: auto;
  }
  button {
    border: 0;
    background: transparent;
    color: var(--ink-2);
  }
  button:hover {
    text-decoration: underline;
  }
  @media (max-width: 560px) {
    header .wrap {
      gap: 4px;
      padding-top: 12px;
    }
    nav {
      order: 3;
      flex-basis: 100%;
    }
  }
</style>
