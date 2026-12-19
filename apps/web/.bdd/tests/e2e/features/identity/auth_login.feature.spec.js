// Generated from: e2e\features\identity\auth_login.feature
import { test } from "playwright-bdd";

test.describe('Login screen', () => {

  test('Login leads to a role-filtered shell', { tag: ['@AUTH-001', '@AUTH-004', '@screen-AUTH-01', '@phase-1'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('a staff user with valid credentials', null, { page }); 
    await When('the user logs in through the login screen', null, { page }); 
    await Then('the application shell shows only modules permitted to that role', null, { page }); 
    await And('the user, role and department are visible in the top bar', null, { page }); 
  });

  test('Locked account shows a safe message', { tag: ['@AUTH-001', '@AUTH-004', '@screen-AUTH-01', '@phase-1'] }, async ({ Given, When, Then, And, page }) => { 
    await Given('an account locked after five failed logins', null, { page }); 
    await When('the user tries to log in again', null, { page }); 
    await Then('a plain-language lockout message is shown', null, { page }); 
    await And('no password hint is displayed', null, { page }); 
  });

});

// == technical section ==

test.use({
  $test: [({}, use) => use(test), { scope: 'test', box: true }],
  $uri: [({}, use) => use('e2e\\features\\identity\\auth_login.feature'), { scope: 'test', box: true }],
  $bddFileData: [({}, use) => use(bddFileData), { scope: "test", box: true }],
});

const bddFileData = [ // bdd-data-start
  {"pwTestLine":6,"pickleLine":6,"tags":["@AUTH-001","@AUTH-004","@screen-AUTH-01","@phase-1"],"steps":[{"pwStepLine":7,"gherkinStepLine":7,"keywordType":"Context","textWithKeyword":"Given a staff user with valid credentials","stepMatchArguments":[]},{"pwStepLine":8,"gherkinStepLine":8,"keywordType":"Action","textWithKeyword":"When the user logs in through the login screen","stepMatchArguments":[]},{"pwStepLine":9,"gherkinStepLine":9,"keywordType":"Outcome","textWithKeyword":"Then the application shell shows only modules permitted to that role","stepMatchArguments":[]},{"pwStepLine":10,"gherkinStepLine":10,"keywordType":"Outcome","textWithKeyword":"And the user, role and department are visible in the top bar","stepMatchArguments":[]}]},
  {"pwTestLine":13,"pickleLine":12,"tags":["@AUTH-001","@AUTH-004","@screen-AUTH-01","@phase-1"],"steps":[{"pwStepLine":14,"gherkinStepLine":13,"keywordType":"Context","textWithKeyword":"Given an account locked after five failed logins","stepMatchArguments":[]},{"pwStepLine":15,"gherkinStepLine":14,"keywordType":"Action","textWithKeyword":"When the user tries to log in again","stepMatchArguments":[]},{"pwStepLine":16,"gherkinStepLine":15,"keywordType":"Outcome","textWithKeyword":"Then a plain-language lockout message is shown","stepMatchArguments":[]},{"pwStepLine":17,"gherkinStepLine":16,"keywordType":"Outcome","textWithKeyword":"And no password hint is displayed","stepMatchArguments":[]}]},
]; // bdd-data-end