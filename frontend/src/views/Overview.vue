<script setup lang="ts">
// 旧 workbench.html 入口会带着 ?module= 过来，按同名路径打开模块。
const target = new URLSearchParams(window.location.search).get('module')
if (target) window.location.replace(`/${target}`)
</script>

<template>
  <section class="page">
    <header class="page-head">
      <div>
        <h2>运营概览</h2>
        <p class="page-desc">工作台入口；从旧书签进入时会直接打开对应业务模块。</p>
      </div>
    </header>
  </section>
</template>
