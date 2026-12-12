<script setup lang="ts">
defineProps<{ year: number }>()
</script>

<template>
  <footer class="dashboard-footer">
    <div class="dashboard-footer-inner">
      <span class="dashboard-footer-item">
        © {{ year }}
        <a href="" title="重新打开当前视图">V2EX 看板</a>
        <a class="project-link" href="https://github.com/taifuer/v2ex_scrapy" target="_blank" rel="noreferrer" aria-label="GitHub 项目" title="在 GitHub 查看源码">
          <img src="../assets/mark-github.svg" width="18" height="18" alt="" />
        </a>
      </span>
    </div>
  </footer>
</template>
